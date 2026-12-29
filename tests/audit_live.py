"""Fetch all configured REST sources in isolated state and audit normalised output."""

import os, sys, tempfile, statistics, time, hashlib, json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
tmp = tempfile.TemporaryDirectory()
os.environ["ASTER_STATE"] = tmp.name
import engine, pinksheet, microstructure
from providers import CATALOG, FX

engine.init()
groups = [FX, list(pinksheet.SERIES)] + [
    [k] for k in CATALOG if k not in FX and k not in pinksheet.SERIES
]
started = time.time()
with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(engine.ingest, groups))
fails = []
print("# Live integration audit\n")
print(
    "| ID | Source | Records | Latest period | Status | SHA-256 prefix of normalised records |\n|---|---|---:|---|---|---|"
)
for k in CATALOG:
    s = engine.snapshot(k, True)
    rows = s["rows"]
    ok = (
        bool(rows)
        and all(a["date"] <= b["date"] for a, b in zip(rows, rows[1:]))
        and s["status"] == "retrieved"
    )
    if not ok:
        fails.append(k)
    print(
        "|",
        k,
        "|",
        s["source"],
        "|",
        len(rows),
        "|",
        (s["last"] or {}).get("date"),
        "|",
        "PASS" if ok else s["error"],
        "|",
        hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16],
        "|",
    )
dur = time.time() - started
res = microstructure.trades("BTCUSDT")
print("\nBTCUSDT REST aggregate tape:", res["status"], len(res["rows"]), "trades.")
if not res["rows"]:
    fails.append("tape")
times = []
for i in range(30):
    t = time.perf_counter()
    for k in CATALOG:
        engine.snapshot(k)
    times.append((time.perf_counter() - t) * 1000)
p95 = sorted(times)[28]
print(
    f"\nFull fetch: {dur:.2f}s. Cached directory assembly (30 runs): median {statistics.median(times):.1f} ms, p95 {p95:.1f} ms. Server-side objective <250 ms on this machine."
)
if p95 >= 250:
    fails.append("cache budget")
print("\nFailures:", fails or "none")
sys.exit(bool(fails))
