# Sample API session

Real output captured from the demo run described in the README
(seed 42, 120k-tick initial batch + incremental batch).

```bash
$ python3 -m pulsegrid serve
PulseGrid API listening on http://127.0.0.1:8000  (try /health, /api/v1/ohlcv?limit=3)

$ curl localhost:8000/health
{"status": "ok", "silver_ticks": 140200, "ohlcv_windows": 11303, "quarantined": 1120}

$ curl 'localhost:8000/api/v1/ohlcv?symbol=SYN0001&limit=2'
{"data": [{"symbol": "SYN0001", "window_start": 1767605400, "open": 147.9394,
"high": 148.5356, "low": 147.5231, "close": 148.5356, "volume": 26992,
"tick_count": 12}, {"symbol": "SYN0001", "window_start": 1767605460,
"open": 148.4134, "high": 148.4134, "low": 147.7098, "close": 148.1103,
"volume": 22589, "tick_count": 8}], "limit": 2, "offset": 0, "count": 2}

$ curl localhost:8000/api/v1/institutions/INST-001/history
# SCD-2 versions: rating A (closed) -> rating AA (current)

$ curl localhost:8000/nope        # -> 404 {"error": "not_found", ...}
$ curl 'localhost:8000/api/v1/ohlcv?limit=0'   # -> 400 bad pagination
```
