"""Serving layer: a small REST API over the gold marts.

Standard-library ``http.server`` only -- no framework, no installs.
Endpoints return JSON with proper status codes and limit/offset pagination.
"""
from __future__ import annotations

import json
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def _page(params: dict) -> tuple[int, int]:
    try:
        limit = int(params.get("limit", ["50"])[0])
        offset = int(params.get("offset", ["0"])[0])
    except ValueError:
        raise ValueError("limit/offset must be integers")
    if not (1 <= limit <= 500) or offset < 0:
        raise ValueError("limit must be 1..500 and offset >= 0")
    return limit, offset


class PulseGridAPI:
    """Transport-independent handler so tests can call it without sockets."""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def _query(self, sql, params=()):
        conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def handle(self, method: str, raw_path: str) -> tuple[int, dict]:
        parsed = urlparse(raw_path)
        path, params = parsed.path.rstrip("/") or "/", parse_qs(parsed.query)
        if method != "GET":
            return 405, {"error": "method_not_allowed", "method": method}
        try:
            limit, offset = _page(params)
        except ValueError as exc:
            return 400, {"error": "bad_request", "detail": str(exc)}

        try:
            if path == "/health":
                counts = self._query(
                    "SELECT (SELECT COUNT(*) FROM silver_ticks) AS silver_ticks,"
                    "(SELECT COUNT(*) FROM gold_ohlcv_1m) AS ohlcv_windows,"
                    "(SELECT COUNT(*) FROM quarantine) AS quarantined")
                return 200, {"status": "ok", **counts[0]}
            if path == "/api/v1/ohlcv":
                symbol = params.get("symbol", [None])[0]
                sql = "SELECT * FROM gold_ohlcv_1m"
                args: list = []
                if symbol:
                    sql += " WHERE symbol = ?"
                    args.append(symbol)
                sql += " ORDER BY window_start, symbol LIMIT ? OFFSET ?"
                rows = self._query(sql, (*args, limit, offset))
                return 200, {"data": rows, "limit": limit, "offset": offset,
                             "count": len(rows)}
            if path == "/api/v1/institutions":
                rows = self._query(
                    "SELECT institution_id,name,sector,country,rating,"
                    "aum_usd_m,effective_from FROM dim_institution "
                    "WHERE is_current=1 ORDER BY institution_id "
                    "LIMIT ? OFFSET ?", (limit, offset))
                return 200, {"data": rows, "count": len(rows)}
            m = re.fullmatch(r"/api/v1/institutions/([\w-]+)/history", path)
            if m:
                rows = self._query(
                    "SELECT institution_id,name,sector,country,rating,"
                    "aum_usd_m,effective_from,effective_to,is_current "
                    "FROM dim_institution WHERE institution_id=? "
                    "ORDER BY effective_from", (m.group(1),))
                if not rows:
                    return 404, {"error": "not_found",
                                 "detail": f"institution {m.group(1)}"}
                return 200, {"data": rows, "count": len(rows)}
            if path == "/api/v1/exposure":
                rows = self._query(
                    "SELECT * FROM gold_institution_exposure "
                    "ORDER BY traded_value DESC LIMIT ? OFFSET ?",
                    (limit, offset))
                return 200, {"data": rows, "count": len(rows)}
            if path == "/api/v1/quality":
                rows = self._query(
                    "SELECT * FROM gold_quality_scorecard ORDER BY check_name")
                return 200, {"data": rows, "count": len(rows)}
            if path == "/api/v1/quarantine":
                rows = self._query(
                    "SELECT entity,batch_id,reason,COUNT(*) AS records "
                    "FROM quarantine GROUP BY entity,batch_id,reason "
                    "ORDER BY records DESC")
                return 200, {"data": rows, "count": len(rows)}
            if path == "/api/v1/lineage":
                rows = self._query(
                    "SELECT run_id,batch_id,status,duration_ms,counts_json "
                    "FROM runs ORDER BY started_ts DESC LIMIT ? OFFSET ?",
                    (limit, offset))
                for r in rows:
                    r["counts"] = json.loads(r.pop("counts_json") or "{}")
                return 200, {"data": rows, "count": len(rows)}
        except sqlite3.OperationalError as exc:
            return 503, {"error": "database_unavailable", "detail": str(exc)}
        return 404, {"error": "not_found", "path": path}


def serve(db_path: str, host: str = "127.0.0.1", port: int = 8000):
    api = PulseGridAPI(db_path)

    class Handler(BaseHTTPRequestHandler):
        def _respond(self, method):
            status, body = api.handle(method, self.path)
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            self._respond("GET")

        def do_POST(self):
            self._respond("POST")

        def log_message(self, *args):  # keep stdout clean
            pass

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"PulseGrid API listening on http://{host}:{port}  "
          f"(try /health, /api/v1/ohlcv?limit=3)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
