#!/usr/bin/env python3
"""Tiny HTTP server for the Hermes usage dashboard.

  GET  /             -> $HERMES_HOME/dashboard/index.html
  GET  /data.json    -> live aggregation (cached 15 s)
  GET  /health       -> ok
  POST /api/prices   -> {"models": {"<model>": {"in": <float>, "out": <float>}}}  (EUR per 100M tokens)

Env: HERMES_HOME (default ~/.hermes), USAGE_DASH_HOST (default 0.0.0.0),
     USAGE_DASH_PORT (default 8643).
Binds 0.0.0.0 by default so the dashboard is reachable from phone/laptop in the LAN.
There is no authentication: keep it on a trusted network or set USAGE_DASH_HOST=127.0.0.1.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_stats  # noqa: E402

HOST = os.environ.get("USAGE_DASH_HOST", "0.0.0.0")
PORT = int(os.environ.get("USAGE_DASH_PORT", "8643"))
INDEX = os.path.join(os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes"), "dashboard", "index.html")
TTL = 15

_lock = threading.Lock()
_cache = {"t": 0.0, "body": b""}


def data_json() -> bytes:
    with _lock:
        if time.time() - _cache["t"] < TTL and _cache["body"]:
            return _cache["body"]
    body = json.dumps(usage_stats.build(), ensure_ascii=False).encode("utf-8")
    with _lock:
        _cache.update(t=time.time(), body=body)
    return body


def save_prices(payload: dict) -> int:
    """Validate {model: {in, out}} numbers (EUR per 100M tokens) and store prices.json atomically."""
    models_in = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models_in, dict):
        raise ValueError("erwartet: {\"models\": {\"<modell>\": {\"in\": zahl, \"out\": zahl}}}")
    cleaned: dict[str, dict[str, float]] = {}
    for name, p in models_in.items():
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            raise ValueError("ungültiger Modellname")
        if not isinstance(p, dict):
            raise ValueError(f"ungültiger Eintrag für {name}")
        vals = {}
        for key in ("in", "out"):
            try:
                v = float(p.get(key) or 0)
            except (TypeError, ValueError):
                raise ValueError(f"kein Zahlenwert bei {name}/{key}")
            if not (0 <= v <= 1_000_000):
                raise ValueError(f"Wert ausserhalb 0..1 000 000 bei {name}/{key}")
            vals[key] = round(v, 6)
        if vals["in"] > 0 or vals["out"] > 0:
            cleaned[name.strip()] = vals
    target = usage_stats.PRICES_PATH
    os.makedirs(os.path.dirname(target), exist_ok=True)
    tmp = target + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"currency": "EUR", "unit": "per_100m_tokens",
                   "updated_at": int(time.time()), "models": cleaned}, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, target)
    with _lock:
        _cache.update(t=0.0, body=b"")
    return len(cleaned)


class Handler(BaseHTTPRequestHandler):
    server_version = "HermesUsage/1.0"

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        try:
            if path in ("/", "/index.html"):
                with open(INDEX, "rb") as fh:
                    self._send(200, fh.read(), "text/html; charset=utf-8")
            elif path == "/data.json":
                self._send(200, data_json(), "application/json; charset=utf-8")
            elif path == "/health":
                self._send(200, b"ok\n", "text/plain; charset=utf-8")
            else:
                self._send(404, b"not found\n", "text/plain; charset=utf-8")
        except Exception as exc:  # keep the server alive on DB hiccups
            self._send(500, f"error: {exc}\n".encode(), "text/plain; charset=utf-8")

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path != "/api/prices":
            self._send(404, b"not found\n", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 100_000:
                raise ValueError("Body fehlt oder zu gross")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            n = save_prices(payload)
            body = json.dumps({"ok": True, "saved": n}).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
        except Exception as exc:
            body = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
            self._send(400, body, "application/json; charset=utf-8")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), fmt % args))


if __name__ == "__main__":
    ThreadingHTTPServer.allow_reuse_address = True
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"usage dashboard on http://{HOST}:{PORT}/ (index={INDEX})", flush=True)
    srv.serve_forever()
