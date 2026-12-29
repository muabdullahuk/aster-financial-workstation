"""Bounded, per-symbol cache of venue-stamped public trades."""

import json
import threading
import time
from urllib.error import HTTPError
from providers import CATALOG, fetch, number

locks = {
    k: threading.Lock() for k, v in CATALOG.items() if v["group"] == "Digital assets"
}
cache = {}


def trades(key):
    if key not in locks:
        raise ValueError("Unknown spot instrument")
    with locks[key]:
        now = time.time()
        if key in cache and now < cache[key]["next"]:
            return cache[key]
        url = "https://data-api.binance.vision/api/v3/aggTrades?limit=12&symbol=" + key
        old = cache.get(key, {})
        data = dict(
            source="Binance",
            venue="Binance spot",
            instrument=key,
            currency="USDT",
            url=url,
            classification="Polled aggregate trades",
            success=old.get("success"),
            rows=old.get("rows", []),
        )
        try:
            seen = {}
            for r in json.loads(fetch(url)):
                p, q, t = number(r["p"]), number(r["q"]), int(r["T"])
                if min(p, q) <= 0 or not 0 < t <= int((time.time() + 5) * 1000):
                    raise ValueError("Invalid reported trade")
                seen[int(r["a"])] = dict(price=p, quantity=q, ms=t)
            if not seen:
                raise ValueError("Empty trade response")
            data.update(
                rows=[v for _, v in sorted(seen.items(), reverse=True)],
                success=time.time(),
                status="retrieved",
                next=time.time() + 15,
            )
        except Exception as exc:
            wait = 60
            if isinstance(exc, HTTPError) and exc.code in (418, 429):
                retry = exc.headers.get("Retry-After", "300")
                wait = max(300, int(retry)) if retry.isdigit() else 3600
            data.update(
                status="stale cache" if data["rows"] else "unavailable",
                error=str(exc)[:120],
                next=time.time() + wait,
            )
        cache[key] = data
        return data
