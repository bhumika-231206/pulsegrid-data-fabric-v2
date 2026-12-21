"""Deterministic synthetic source simulators.

Every record produced here is synthetic and clearly labelled as such.
The generators deliberately inject the pathologies a real financial-data
feed exhibits -- exact duplicates, out-of-order arrival, late events,
contract violations and schema evolution (new fields appearing mid-stream)
-- so the pipeline's defences are exercised, not just described.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

# Fixed session anchor: 2026-01-05 09:30:00 UTC.
SESSION_START = 1767605400
SESSION_MINUTES = 120

SECTORS = ["Banking", "Insurance", "Asset Management", "Real Estate", "Payments"]
COUNTRIES = ["PK", "AE", "GB", "US", "SG", "DE"]
RATINGS = ["AAA", "AA", "A", "BBB", "BB"]
ASSET_CLASSES = ["Equity", "Bond", "REIT", "ETF"]


@dataclass
class SourceBatch:
    """One delivery from the simulated upstream systems."""

    batch_id: str
    institutions_cdc: list[dict] = field(default_factory=list)
    instruments: list[dict] = field(default_factory=list)
    ticks: list[dict] = field(default_factory=list)
    filings: list[dict] = field(default_factory=list)
    injected: dict = field(default_factory=dict)


def generate_institutions(rng: random.Random, count: int = 25) -> list[dict]:
    institutions = []
    for i in range(1, count + 1):
        institutions.append(
            {
                "institution_id": f"INST-{i:03d}",
                "name": f"Synthetic Financial Group {i:02d}",
                "sector": rng.choice(SECTORS),
                "country": rng.choice(COUNTRIES),
                "rating": rng.choice(RATINGS),
                "aum_usd_m": round(rng.uniform(500, 90000), 1),
            }
        )
    return institutions


def generate_instruments(rng: random.Random, institutions: list[dict],
                         per_institution: int = 3) -> list[dict]:
    instruments = []
    n = 0
    for inst in institutions:
        for _ in range(per_institution):
            n += 1
            instruments.append(
                {
                    "symbol": f"SYN{n:04d}",
                    "institution_id": inst["institution_id"],
                    "asset_class": rng.choice(ASSET_CLASSES),
                    "currency": rng.choice(["USD", "PKR", "GBP", "EUR"]),
                    "base_price": round(rng.uniform(5, 400), 2),
                }
            )
    return instruments


def generate_ticks(rng: random.Random, instruments: list[dict], count: int,
                   start_ts: int = SESSION_START,
                   minutes: int = SESSION_MINUTES,
                   duplicate_rate: float = 0.02,
                   invalid_rate: float = 0.008) -> tuple[list[dict], dict]:
    """Generate a tick stream with duplicates, invalids and shuffled arrival."""
    prices = {i["symbol"]: i["base_price"] for i in instruments}
    symbols = [i["symbol"] for i in instruments]
    ticks: list[dict] = []
    for seq in range(count):
        symbol = rng.choice(symbols)
        drift = rng.gauss(0, 0.0015)
        prices[symbol] = max(0.05, round(prices[symbol] * (1 + drift), 4))
        tick = {
            "tick_id": f"T{seq:08d}",
            "symbol": symbol,
            # Event time advances with generation order (so each symbol's
            # price path is coherent in event time); arrival order is
            # shuffled afterwards to simulate out-of-order delivery.
            "event_ts": start_ts + int(seq * minutes * 60 / max(count, 1))
            + rng.randrange(5),
            "price": prices[symbol],
            "volume": rng.randint(1, 5000),
            "source": rng.choice(["exchange-feed-a", "exchange-feed-b", "dark-pool-c"]),
        }
        # Schema evolution: a new field appears part-way through the stream.
        if seq > count // 2:
            tick["venue_mic"] = rng.choice(["XKAR", "XLON", "XNYS"])
        ticks.append(tick)

    injected = {"duplicates": 0, "invalid": 0}
    n_dup = int(count * duplicate_rate)
    for _ in range(n_dup):
        ticks.append(dict(rng.choice(ticks)))
        injected["duplicates"] += 1

    n_invalid = int(count * invalid_rate)
    valid_snapshot = list(ticks)
    for k in range(n_invalid):
        bad = dict(rng.choice(valid_snapshot))
        bad["tick_id"] = f"BAD{k:06d}"
        kind = k % 3
        if kind == 0:
            bad["price"] = -abs(bad["price"])          # range violation
        elif kind == 1:
            bad["symbol"] = "UNKNOWN-XYZ"              # referential violation
        else:
            bad["price"] = None                        # not-null violation
        ticks.append(bad)
        injected["invalid"] += 1

    rng.shuffle(ticks)  # out-of-order arrival, like a real feed
    return ticks, injected


def generate_filings(rng: random.Random, institutions: list[dict]) -> list[dict]:
    filings = []
    for inst in institutions:
        for q in range(1, 5):
            filings.append(
                {
                    "filing_id": f"{inst['institution_id']}-2025Q{q}",
                    "institution_id": inst["institution_id"],
                    "filing_type": "10-Q" if q < 4 else "10-K",
                    "period": f"2025-Q{q}",
                    "revenue_usd_m": round(rng.uniform(50, 5000), 1),
                    "net_income_usd_m": round(rng.uniform(-200, 1200), 1),
                }
            )
    return filings


def institution_cdc_events(rng: random.Random, institutions: list[dict],
                           updates: int = 12) -> list[dict]:
    """Initial snapshot as CDC inserts, then rating/AUM change events."""
    events = []
    for inst in institutions:
        events.append({**inst, "op": "I", "effective_ts": SESSION_START - 86400})
    for inst in rng.sample(institutions, min(updates, len(institutions))):
        changed = dict(inst)
        changed["rating"] = rng.choice([r for r in RATINGS if r != inst["rating"]])
        changed["aum_usd_m"] = round(inst["aum_usd_m"] * rng.uniform(0.85, 1.25), 1)
        events.append({**changed, "op": "U",
                       "effective_ts": SESSION_START + rng.randrange(3600)})
    return events


def generate_batch(seed: int = 42, ticks: int = 120_000,
                   batch_id: str = "batch-0001") -> SourceBatch:
    rng = random.Random(seed)
    institutions = generate_institutions(rng)
    instruments = generate_instruments(rng, institutions)
    tick_rows, injected = generate_ticks(rng, instruments, ticks)
    return SourceBatch(
        batch_id=batch_id,
        institutions_cdc=institution_cdc_events(rng, institutions),
        instruments=instruments,
        ticks=tick_rows,
        filings=generate_filings(rng, institutions),
        injected=injected,
    )


def generate_incremental_batch(seed: int = 43, ticks: int = 20_000,
                               batch_id: str = "batch-0002",
                               late_ticks: int = 200) -> SourceBatch:
    """A follow-up batch: new ticks after the session, plus late arrivals
    whose event time falls inside the already-processed window."""
    rng = random.Random(seed)
    # Replicate batch 1's reference data exactly (same seed, same call order)
    # so re-delivered instruments are true idempotent upserts.
    ref_rng = random.Random(42)
    institutions = generate_institutions(ref_rng)
    instruments = generate_instruments(ref_rng, institutions)
    start = SESSION_START + SESSION_MINUTES * 60 + 60
    tick_rows, injected = generate_ticks(rng, instruments, ticks, start_ts=start,
                                         minutes=30)
    for t in tick_rows:
        t["tick_id"] = "N" + t["tick_id"][1:]
    late = []
    for k in range(late_ticks):
        inst = rng.choice(instruments)
        late.append(
            {
                "tick_id": f"LATE{k:06d}",
                "symbol": inst["symbol"],
                # 1-4 minutes before the previous watermark: inside the
                # default 5-minute allowed lateness, so accepted + flagged.
                "event_ts": start - rng.randint(60, 240),
                "price": round(inst["base_price"] * rng.uniform(0.98, 1.02), 4),
                "volume": rng.randint(1, 1000),
                "source": "exchange-feed-a",
            }
        )
    tick_rows.extend(late)
    rng.shuffle(tick_rows)
    injected["late"] = late_ticks
    return SourceBatch(batch_id=batch_id, instruments=instruments,
                       ticks=tick_rows, injected=injected)
