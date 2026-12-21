"""Generate a self-contained SVG dashboard from the PulseGrid database.

Standard library only. Usage:
    python3 -m pulsegrid.visualize            # writes docs/assets/dashboard.svg
    python3 -m pulsegrid.visualize --db pulsegrid.db --out dashboard.svg
"""
import argparse
import html
import math
import sqlite3
from pathlib import Path

BG, CARD, INK, MUTED = "#0b1220", "#111c30", "#e8eef7", "#8fa3bf"
TEAL, MINT, AMBER, ROSE, VIOLET = "#2dd4bf", "#6ee7b7", "#fbbf24", "#fb7185", "#a78bfa"
FONT = "font-family='Segoe UI,Helvetica,Arial,sans-serif'"


def esc(s):
    return html.escape(str(s))


def card(x, y, w, h, title):
    return (f"<rect x='{x}' y='{y}' width='{w}' height='{h}' rx='14' fill='{CARD}'/>"
            f"<text x='{x+18}' y='{y+30}' fill='{INK}' font-size='15' font-weight='700' {FONT}>{esc(title)}</text>")


def build(db_path):
    c = sqlite3.connect(db_path)
    q = lambda sql, *a: c.execute(sql, a).fetchall()
    bronze = q("select count(*) from bronze_events")[0][0]
    silver = q("select count(*) from silver_ticks")[0][0]
    ohlcv = q("select count(*) from gold_ohlcv_1m")[0][0]
    quar = q("select count(*) from quarantine")[0][0]
    symbol = q("select symbol from silver_ticks group by symbol order by count(*) desc limit 1")[0][0]
    candles = q("select open,high,low,close,volume from gold_ohlcv_1m where symbol=? "
                "order by window_start limit 90", symbol)
    reasons = q("select reason,count(*) from quarantine group by reason order by count(*) desc")
    exposure = q("select name,sector,traded_value from gold_institution_exposure "
                 "order by traded_value desc limit 6")
    sectors = q("select sector,sum(aum_usd_m) from dim_institution where is_current=1 "
                "group by sector order by sum(aum_usd_m) desc")

    W, H = 1240, 820
    s = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{W}' height='{H}' viewBox='0 0 {W} {H}'>",
         f"<rect width='{W}' height='{H}' fill='{BG}'/>",
         f"<text x='36' y='52' fill='{INK}' font-size='30' font-weight='800' {FONT}>PulseGrid — pipeline results</text>",
         f"<text x='36' y='80' fill='{MUTED}' font-size='14' {FONT}>Synthetic seeded data · medallion lakehouse · generated from pulsegrid.db</text>"]

    kpis = [("Bronze events", f"{bronze:,}", TEAL), ("Silver ticks", f"{silver:,}", MINT),
            ("Gold OHLCV windows", f"{ohlcv:,}", AMBER), ("Quarantined", f"{quar:,}", ROSE)]
    for i, (label, value, colour) in enumerate(kpis):
        x = 36 + i * 296
        s.append(f"<rect x='{x}' y='104' width='276' height='92' rx='14' fill='{CARD}'/>"
                 f"<rect x='{x}' y='104' width='6' height='92' rx='3' fill='{colour}'/>"
                 f"<text x='{x+22}' y='140' fill='{MUTED}' font-size='13' {FONT}>{label}</text>"
                 f"<text x='{x+22}' y='178' fill='{INK}' font-size='32' font-weight='800' {FONT}>{value}</text>")

    # Candlestick + volume
    x0, y0, w, h = 36, 220, 760, 330
    s.append(card(x0, y0, w, h, f"{symbol} — 1-minute OHLCV (first {len(candles)} windows)"))
    lo = min(r[2] for r in candles); hi = max(r[1] for r in candles)
    vmax = max(r[4] for r in candles)
    px, py, pw, ph = x0 + 56, y0 + 52, w - 84, 196
    for g in range(5):
        gy = py + ph * g / 4
        val = hi - (hi - lo) * g / 4
        s.append(f"<line x1='{px}' y1='{gy}' x2='{px+pw}' y2='{gy}' stroke='#22314d'/>"
                 f"<text x='{px-8}' y='{gy+4}' fill='{MUTED}' font-size='11' text-anchor='end' {FONT}>{val:.0f}</text>")
    step = pw / len(candles)
    Y = lambda v: py + (hi - v) / (hi - lo) * ph
    for i, (o, hh, ll, cl, vol) in enumerate(candles):
        cx = px + i * step + step / 2
        colour = MINT if cl >= o else ROSE
        s.append(f"<line x1='{cx:.1f}' y1='{Y(hh):.1f}' x2='{cx:.1f}' y2='{Y(ll):.1f}' stroke='{colour}'/>"
                 f"<rect x='{cx-step*0.32:.1f}' y='{Y(max(o,cl)):.1f}' width='{step*0.64:.1f}' "
                 f"height='{max(1.5, abs(Y(o)-Y(cl))):.1f}' fill='{colour}'/>"
                 f"<rect x='{cx-step*0.32:.1f}' y='{py+ph+44-vol/vmax*38:.1f}' width='{step*0.64:.1f}' "
                 f"height='{vol/vmax*38:.1f}' fill='{TEAL}' opacity='0.55'/>")
    s.append(f"<text x='{px}' y='{py+ph+62}' fill='{MUTED}' font-size='11' {FONT}>volume</text>")

    # Funnel
    x0, y0, w, h = 820, 220, 384, 330
    s.append(card(x0, y0, w, h, "Medallion funnel"))
    stages = [("Bronze", bronze, "#b45309"), ("Silver", silver, "#94a3b8"),
              ("Gold windows", ohlcv, AMBER), ("Quarantine", quar, ROSE)]
    for i, (label, value, colour) in enumerate(stages):
        bw = 40 + (w - 170) * math.log10(value) / math.log10(bronze)
        yy = y0 + 62 + i * 62
        s.append(f"<text x='{x0+18}' y='{yy+22}' fill='{MUTED}' font-size='13' {FONT}>{label}</text>"
                 f"<rect x='{x0+118}' y='{yy}' width='{bw:.0f}' height='30' rx='7' fill='{colour}'/>"
                 f"<text x='{x0+126+bw:.0f}' y='{yy+21}' fill='{INK}' font-size='13' font-weight='700' {FONT}>{value:,}</text>")
    s.append(f"<text x='{x0+18}' y='{y0+h-16}' fill='{MUTED}' font-size='11' {FONT}>bar length log-scaled · duplicates &amp; invalids never reach silver</text>")

    # Quarantine donut
    x0, y0, w, h = 36, 574, 384, 210
    s.append(card(x0, y0, w, h, "Quarantine by contract rule"))
    total = sum(n for _, n in reasons) or 1
    colours = [ROSE, AMBER, VIOLET]
    cx, cy, r, angle = x0 + 104, y0 + 122, 62, -90
    for (_, n), colour in zip(reasons, colours):
        sweep = 360 * n / total
        a1, a2 = math.radians(angle), math.radians(angle + sweep)
        large = 1 if sweep > 180 else 0
        s.append(f"<path d='M {cx+44*math.cos(a1):.1f} {cy+44*math.sin(a1):.1f} "
                 f"L {cx+r*math.cos(a1):.1f} {cy+r*math.sin(a1):.1f} "
                 f"A {r} {r} 0 {large} 1 {cx+r*math.cos(a2):.1f} {cy+r*math.sin(a2):.1f} "
                 f"L {cx+44*math.cos(a2):.1f} {cy+44*math.sin(a2):.1f} "
                 f"A 44 44 0 {large} 0 {cx+44*math.cos(a1):.1f} {cy+44*math.sin(a1):.1f} Z' fill='{colour}'/>")
        angle += sweep
    for i, (reason, n) in enumerate(reasons):
        yy = y0 + 84 + i * 38
        label = reason.replace("contract:", "").replace(",", " + ")
        s.append(f"<rect x='{x0+196}' y='{yy-11}' width='12' height='12' rx='3' fill='{colours[i]}'/>"
                 f"<text x='{x0+216}' y='{yy}' fill='{INK}' font-size='12.5' {FONT}>{esc(label)}</text>"
                 f"<text x='{x0+216}' y='{yy+17}' fill='{MUTED}' font-size='11.5' {FONT}>{n:,} records · {n/total:.0%}</text>")

    # Exposure bars
    x0, y0, w, h = 444, 574, 760, 210
    s.append(card(x0, y0, w, h, "Top institutions by traded value (gold exposure mart)"))
    vmax = exposure[0][2]
    for i, (name, sector, value) in enumerate(exposure):
        yy = y0 + 56 + i * 25
        bw = (w - 330) * value / vmax
        s.append(f"<text x='{x0+18}' y='{yy+13}' fill='{MUTED}' font-size='12' {FONT}>{esc(name.replace('Synthetic Financial Group','Group'))} · {esc(sector)}</text>"
                 f"<rect x='{x0+238}' y='{yy}' width='{bw:.0f}' height='16' rx='5' fill='{TEAL}' opacity='{1-i*0.11:.2f}'/>"
                 f"<text x='{x0+246+bw:.0f}' y='{yy+13}' fill='{INK}' font-size='12' font-weight='700' {FONT}>${value/1e9:.2f}B</text>")
    s.append("</svg>")
    return "\n".join(s)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default="pulsegrid.db")
    ap.add_argument("--out", default="docs/assets/dashboard.svg")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(args.db), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
