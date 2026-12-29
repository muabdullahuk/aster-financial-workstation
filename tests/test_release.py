import json
import math
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import analytics, backup, engine, providers, stream


class ReleaseChecks(unittest.TestCase):
    def test_option_independent_quadrature(self):
        # Discount a lognormal terminal payoff using a deterministic midpoint integral.
        for spot, strike, sigma in [(80, 100, 0.2), (100, 100, 0.2), (150, 100, 0.45)]:
            n = 24000
            step = 18 / n
            value = 0
            for i in range(n):
                z = -9 + (i + 0.5) * step
                payoff = max(
                    0, spot * math.exp(0.03 - sigma * sigma / 2 + sigma * z) - strike
                )
                value += payoff * math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
            self.assertAlmostEqual(
                value * step * math.exp(-0.03),
                analytics.option(spot, strike, 1, 0.03, sigma)["call"],
                places=5,
            )

    def test_backup_has_correct_ledger_version(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(engine, "ROOT", Path(tmp)),
        ):
            engine.init()
            target = Path(tmp) / "backup.db"
            backup.backup(target)
            c = sqlite3.connect(target)
            try:
                self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], 2)
                self.assertEqual(
                    c.execute("PRAGMA integrity_check").fetchone()[0], "ok"
                )
                self.assertEqual(
                    c.execute("SELECT COUNT(*) FROM marks").fetchone()[0], 0
                )
            finally:
                c.close()
            with self.assertRaises(FileExistsError):
                backup.backup(target)

    def test_newer_db_rejected(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(engine, "ROOT", Path(tmp)),
        ):
            engine.init()
            with engine.db() as c:
                c.execute("PRAGMA user_version=99")
            with self.assertRaises(RuntimeError):
                engine.init()

    def test_stream_deduplication(self):
        from collections import deque

        with patch.object(stream, "buffers", {"BTCUSDT": deque(maxlen=12)}):
            ev = dict(
                e="trade",
                s="BTCUSDT",
                T=int(time.time() * 1000),
                t=42,
                p="100",
                q=".01",
            )
            stream.accept(ev)
            stream.accept(ev)
            stream.accept(dict(ev, t=44, p="-2"))
            self.assertEqual(len(stream.snapshot("BTCUSDT")["rows"]), 1)

    def test_annual_fact_restatement(self):
        base = dict(
            form="10-K",
            start="2022-10-01",
            end="2023-09-30",
            filed="2023-11-03",
            accn="0000320193-23-000001",
            val=120,
        )
        payload = dict(
            cik=320193,
            tag="NetIncomeLoss",
            taxonomy="us-gaap",
            units={
                "USD": [
                    base,
                    dict(
                        base, filed="2024-11-01", accn="0000320193-24-000002", val=118
                    ),
                    dict(base, start="2023-07-01", val=40),
                ]
            },
        )
        x = providers.decode("AAPL-NET", json.dumps(payload).encode())
        self.assertEqual(len(x), 1)
        self.assertEqual(x[0]["value"], 118)

    def test_gap_rejects_backtest(self):
        rows = [
            dict(date=d, value=v, open=v)
            for d, v in [
                ("2025-01-01", 1),
                ("2025-01-02", 2),
                ("2025-01-04", 3),
                ("2025-01-05", 4),
            ]
        ]
        with self.assertRaisesRegex(ValueError, "gap"):
            analytics.backtest(rows, 2, 10)
