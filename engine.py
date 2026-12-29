import json
import logging
import os
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError

import pinksheet
from providers import CATALOG, FX, decode, fetch
from analytics import analyse, technical

BASE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("ASTER_STATE", BASE / "state"))
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)


@contextmanager
def db():
    conn = sqlite3.connect(ROOT / "aster.db", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    with db() as c:
        c.execute("PRAGMA journal_mode=WAL")
        version = c.execute("PRAGMA user_version").fetchone()[0]
        migrations = sorted((BASE / "migrations").glob("[0-9][0-9][0-9].sql"))
        if version > int(migrations[-1].stem):
            raise RuntimeError("Database requires a newer Aster release")
        for migration in migrations:
            if int(migration.stem) > version:
                c.executescript(
                    "BEGIN IMMEDIATE;\n" + migration.read_text() + "\nCOMMIT;"
                )
        os.chmod(ROOT / "aster.db", 0o600)


def ingest(keys):
    url = CATALOG[keys[0]]["url"]
    if keys == ["UST"]:
        url += str(datetime.now(timezone.utc).year)
    try:
        raw = fetch(url)
        payloads = {k: decode(k, raw) for k in keys}
        now = time.time()
        with db() as c:
            for k, rows in payloads.items():
                c.execute(
                    "INSERT OR REPLACE INTO feed VALUES(?,?,?)",
                    (k, json.dumps(rows, allow_nan=False), now),
                )
                c.execute(
                    "INSERT INTO attempt VALUES(?,?,NULL,1,0) ON CONFLICT(id) DO UPDATE SET checked=excluded.checked,error=NULL,count=count+1,failures=0",
                    (k, now),
                )
                if CATALOG[k]["group"] in ("Digital assets", "Foreign exchange"):
                    for alert in c.execute(
                        "SELECT * FROM alert WHERE instrument=? AND triggered IS NULL",
                        (k,),
                    ).fetchall():
                        since = (
                            alert["seen"]
                            or datetime.fromtimestamp(alert["created"], timezone.utc)
                            .date()
                            .isoformat()
                        )
                        fresh = [v for v in rows if v["date"] > since]
                        if not fresh:
                            continue
                        hit = next(
                            (
                                v
                                for v in fresh
                                if (
                                    v["value"] >= alert["threshold"]
                                    if alert["direction"] == "above"
                                    else v["value"] <= alert["threshold"]
                                )
                            ),
                            None,
                        )
                        last = hit or fresh[-1]
                        c.execute(
                            "UPDATE alert SET seen=?,triggered=?,observed=? WHERE id=?",
                            (
                                last["date"],
                                now if hit else None,
                                last["value"],
                                alert["id"],
                            ),
                        )
    except Exception as exc:
        reason = (
            f"HTTP {exc.code}"
            if isinstance(exc, HTTPError)
            else type(exc).__name__ + ": " + str(exc)[:120]
        )
        with db() as c:
            for k in keys:
                c.execute(
                    "INSERT INTO attempt VALUES(?,?,?,1,1) ON CONFLICT(id) DO UPDATE SET checked=excluded.checked,error=excluded.error,count=count+1,failures=failures+1",
                    (k, time.time(), reason),
                )
            if isinstance(exc, HTTPError) and exc.code in (418, 429):
                retry = exc.headers.get("Retry-After", "300")
                delay = max(300, int(retry)) if retry.isdigit() else 3600
                c.execute(
                    "INSERT OR REPLACE INTO cooldown VALUES(?,?)",
                    (CATALOG[keys[0]]["source"], time.time() + delay),
                )
        logging.warning("%s %s", keys, reason)


PULSE = 0.0


def worker():
    global PULSE
    groups = [FX, list(pinksheet.SERIES)] + [
        [k] for k in CATALOG if k not in FX and k not in pinksheet.SERIES
    ]
    pending = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        while True:
            PULSE = time.time()
            with db() as c:
                attempts = {r["id"]: r for r in c.execute("SELECT * FROM attempt")}
                limits = {
                    r["id"]: r["until"] for r in c.execute("SELECT * FROM cooldown")
                }
            for keys in groups:
                k = keys[0]
                old = attempts.get(k)
                if k in pending and not pending[k].done():
                    continue
                if limits.get(CATALOG[k]["source"], 0) > time.time():
                    continue
                wait = (
                    min(3600, 30 * 2 ** min(old["failures"], 7))
                    if old and old["error"]
                    else CATALOG[k]["ttl"]
                )
                if not old or time.time() - old["checked"] >= wait:
                    pending[k] = pool.submit(ingest, keys)
            time.sleep(5)


def snapshot(key, detail=False):
    meta = CATALOG[key]
    with db() as c:
        row = c.execute("SELECT * FROM feed WHERE id=?", (key,)).fetchone()
        attempt = c.execute("SELECT * FROM attempt WHERE id=?", (key,)).fetchone()
    data = json.loads(row["payload"]) if row else []
    last = data[-1] if data else None
    state = "unavailable" if attempt and attempt["error"] else "pending"
    if row:
        state = (
            "stale cache"
            if (attempt and attempt["error"])
            or time.time() - row["success"] > meta["ttl"] + 60
            else "retrieved"
        )
    result = dict(
        meta,
        status=state,
        success=row["success"] if row else None,
        error=attempt["error"] if attempt else None,
        attempts=attempt["count"] if attempt else 0,
        checked=attempt["checked"] if attempt else None,
        last=last,
        previous=data[-2] if len(data) > 1 else None,
        count=len(data),
    )
    if detail:
        result["rows"] = data
        if key in FX or meta["group"] == "Digital assets":
            result["indicators"] = technical(data)
        result["analytics"] = (
            analyse(data, 365 if meta["group"] == "Digital assets" else 252)
            if key in FX or meta["group"] == "Digital assets"
            else {}
        )
    return result
