"""One optional backend connection multiplexes three public Binance spot streams."""

import asyncio
import json
import logging
import threading
import time
from collections import deque
from providers import CATALOG, number

SYMBOLS = [k for k, v in CATALOG.items() if v["group"] == "Digital assets"]
lock = threading.Lock()
buffers = {key: deque(maxlen=12) for key in SYMBOLS}
state = "starting"
attempts = 0


def snapshot(key):
    with lock:
        return dict(
            instrument=key,
            venue="Binance spot",
            currency="USDT",
            source="Binance",
            classification="Public WebSocket trades",
            status=state,
            attempts=attempts,
            rows=list(buffers[key]),
        )


def accept(event):
    if event.get("e") != "trade" or event.get("s") not in buffers:
        return
    key = event["s"]
    p, q, t, i = (
        number(event["p"]),
        number(event["q"]),
        int(event["T"]),
        int(event["t"]),
    )
    if min(p, q) <= 0 or not 0 < t <= (time.time() + 5) * 1000:
        return
    with lock:
        if buffers[key] and i <= buffers[key][0]["id"]:
            return
        buffers[key].appendleft(
            dict(id=i, ms=t, price=p, quantity=q, received=time.time())
        )


async def run():
    global state, attempts
    try:
        from websockets.asyncio.client import connect
    except ImportError:
        state = "optional dependency missing"
        return
    url = "wss://data-stream.binance.vision/stream?streams=" + "/".join(
        k.lower() + "@trade" for k in SYMBOLS
    )
    delay = 1
    while True:
        attempts += 1
        try:
            state = "connecting"
            async with connect(
                url,
                open_timeout=15,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=3,
                max_size=8192,
            ) as ws:
                state = "connected"
                while True:
                    item = json.loads(await asyncio.wait_for(ws.recv(), 45))
                    accept(item["data"])
                    delay = 1
        except (OSError, TimeoutError, ValueError, KeyError) as exc:
            logging.info("Exchange stream retry: %s", type(exc).__name__)
        except Exception as exc:
            logging.warning("Exchange connection: %s", type(exc).__name__)
        state = "disconnected"
        await asyncio.sleep(delay)
        delay = min(60, 2 * delay)


def worker():
    asyncio.run(run())
