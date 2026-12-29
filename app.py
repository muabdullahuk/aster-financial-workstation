"""Private loopback application. No accounts, secret keys or trading methods."""

import csv
import io
import json
import math
import os
import secrets
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import stream
import research
import microstructure
import ledger
import engine
from analytics import backtest, bond, correlation, dcf, option
from providers import CATALOG, FX

TOKEN = secrets.token_urlsafe(32)
PORT = int(os.environ.get("ASTER_PORT", "8765"))


class Handler(BaseHTTPRequestHandler):
    events = deque()
    event_lock = threading.Lock()

    def within_budget(self):
        with self.event_lock:
            now = time.monotonic()
            while self.events and self.events[0] < now - 60:
                self.events.popleft()
            if len(self.events) >= 360:
                return False
            self.events.append(now)
            return True

    def send(self, status, data, kind="application/json"):
        payload = (
            data
            if isinstance(data, bytes)
            else json.dumps(data, allow_nan=False).encode()
        )
        self.send_response(status)
        for k, v in {
            "Content-Type": kind,
            "Content-Length": str(len(payload)),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; connect-src 'self' wss://data-stream.binance.vision; style-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            "Cross-Origin-Resource-Policy": "same-origin",
        }.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        return (
            self.headers.get("Host") in {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
            and self.headers.get("Sec-Fetch-Site") != "cross-site"
        )

    def do_GET(self):
        if not self.allowed():
            return self.send(403, {"error": "Local access only"})
        if not self.within_budget():
            return self.send(429, {"error": "Local request limit; retry in a minute"})
        path = urlsplit(self.path).path
        if path in ["/", "/app.js", "/style.css"]:
            name = {"/": "index.html"}.get(path, path[1:])
            return self.send(
                200,
                (engine.BASE / "web" / name).read_bytes(),
                {
                    "/": "text/html; charset=utf-8",
                    "/app.js": "application/javascript",
                    "/style.css": "text/css",
                }[path],
            )
        if path.startswith("/api/stream/") and path[12:] in stream.SYMBOLS:
            return self.send(200, stream.snapshot(path[12:]))
        if path.startswith("/api/tape/") and path[10:] in microstructure.locks:
            return self.send(200, microstructure.trades(path[10:]))
        if path == "/api/ledger":
            with engine.db() as c:
                return self.send(200, ledger.report(c))
        if path == "/api/desk":
            with engine.db() as c:
                alerts = [
                    dict(r) for r in c.execute("SELECT * FROM alert ORDER BY id DESC")
                ]
            return self.send(
                200,
                dict(
                    catalog=[engine.snapshot(k) for k in CATALOG],
                    worker=engine.PULSE,
                    alerts=alerts,
                    token=TOKEN,
                ),
            )
        if path.startswith("/api/series/") and path[12:] in CATALOG:
            return self.send(200, engine.snapshot(path[12:], True))
        self.send(404, {"error": "Unknown resource"})

    def do_POST(self):
        if (
            not self.allowed()
            or self.headers.get("X-Aster-Token") != TOKEN
            or self.headers.get("Origin")
            not in (None, "http://" + self.headers["Host"])
        ):
            return self.send(403, {"error": "Session validation failed"})
        if not self.within_budget():
            return self.send(429, {"error": "Local request limit; retry in a minute"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            limit = 256000 if self.path == "/api/ledger/import" else 4096
            if not 0 < length <= limit:
                raise ValueError("Invalid request size")
            args = json.loads(self.rfile.read(length))
            if not isinstance(args, dict):
                raise ValueError("Expected object")
            path = self.path
            if path == "/api/ledger/mark":
                with engine.db() as c:
                    ledger.mark(c, args)
                return self.send(201, {"saved": True})
            if path == "/api/ledger/valuation":
                with engine.db() as c:
                    result = ledger.valuation(c, args["book"], args["day"])
                return self.send(200, result)
            if path == "/api/ledger/import":
                rows = list(csv.DictReader(io.StringIO(args["csv"])))
                if not 0 < len(rows) <= 500 or not set(
                    (
                        "id",
                        "book",
                        "currency",
                        "symbol",
                        "day",
                        "side",
                        "quantity",
                        "price",
                        "fee",
                    )
                ).issubset(rows[0]):
                    raise ValueError("Use journal CSV headers and 1–500 rows")
                with engine.db() as c:
                    c.execute("BEGIN IMMEDIATE")
                    for row in sorted(rows, key=lambda v: v["day"]):
                        ledger.append(c, row)
                return self.send(201, {"processed": len(rows)})
            if path == "/api/ledger":
                with engine.db() as c:
                    result = ledger.append(c, args)
                return self.send(201, result)
            if path == "/api/alerts":
                k = args["instrument"]
                direct = args["direction"]
                val = float(args["threshold"])
                if k not in FX and CATALOG.get(k, {}).get("group") != "Digital assets":
                    raise ValueError("Select a price series")
                if (
                    direct not in ("above", "below")
                    or not math.isfinite(val)
                    or val <= 0
                ):
                    raise ValueError("Invalid threshold")
                with engine.db() as c:
                    c.execute(
                        "INSERT INTO alert(instrument,direction,threshold,created) VALUES(?,?,?,?)",
                        (k, direct, val, time.time()),
                    )
                return self.send(201, {"saved": True})
            if path == "/api/alerts/remove":
                with engine.db() as c:
                    c.execute("DELETE FROM alert WHERE id=?", (int(args["id"]),))
                return self.send(200, {"removed": True})
            if path == "/api/research":
                return self.send(200, research.evidence(args["query"]))
            if path == "/api/correlation":
                a, b = [engine.snapshot(args[k], True) for k in ("left", "right")]
                if (
                    a["group"] != b["group"]
                    or a["id"] == b["id"]
                    or a["group"]
                    not in ("Digital assets", "Foreign exchange", "Commodities")
                ):
                    raise ValueError(
                        "Select two distinct series of the same asset class"
                    )
                return self.send(200, correlation(a["rows"], b["rows"]))
            if path == "/api/backtest":
                s = engine.snapshot(args["instrument"], True)
                if s["group"] != "Digital assets":
                    raise ValueError("Daily OHLC required")
                return self.send(
                    200, backtest(s["rows"], float(args["window"]), float(args["bps"]))
                )
            if path in ("/api/model/options", "/api/model/dcf", "/api/model/bond"):
                inputs = {k: float(v) for k, v in args.items()}
                if any(not math.isfinite(v) or abs(v) > 1e16 for v in inputs.values()):
                    raise ValueError("Invalid numeric input")
                return self.send(
                    200,
                    {"options": option, "dcf": dcf, "bond": bond}[path.split("/")[-1]](
                        **inputs
                    ),
                )
            self.send(404, {"error": "Unknown resource"})
        except (
            TypeError,
            KeyError,
            ValueError,
            AttributeError,
            OverflowError,
            ZeroDivisionError,
        ) as exc:
            self.send(400, {"error": str(exc)[:180]})


class LocalServer(ThreadingHTTPServer):
    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(20)
        return sock, addr


if __name__ == "__main__":
    os.umask(0o077)
    engine.init()
    bind = "0.0.0.0" if "--container" in sys.argv else "127.0.0.1"
    server = LocalServer((bind, PORT), Handler)
    threading.Thread(target=engine.worker, daemon=True).start()
    threading.Thread(target=stream.worker, daemon=True).start()
    print(f"Aster running on http://127.0.0.1:{PORT}", flush=True)
    server.serve_forever()
