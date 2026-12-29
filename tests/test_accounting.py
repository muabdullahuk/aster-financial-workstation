from pathlib import Path
import sqlite3
import unittest
from uuid import uuid4
import analytics, ledger


class Marking(unittest.TestCase):
    def test_marks_asof_and_missing_values(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(
            (Path(__file__).resolve().parents[1] / "migrations/002.sql").read_text()
        )
        for symbol in ["A", "B"]:
            with c:
                ledger.append(
                    c,
                    dict(
                        id=str(uuid4()),
                        book="Main",
                        currency="GBP",
                        symbol=symbol,
                        side="buy",
                        day="2024-01-01",
                        quantity="2",
                        price="100",
                        fee="1",
                    ),
                )
        with c:
            ledger.mark(c, dict(book="Main", symbol="A", day="2024-01-02", price=110))
        self.assertIsNone(ledger.valuation(c, "Main", "2024-01-02")["total"])
        with c:
            ledger.mark(c, dict(book="Main", symbol="B", day="2024-01-02", price=90))
        v = ledger.valuation(c, "Main", "2024-01-02")
        self.assertEqual(v["total"], "400")
        self.assertEqual(v["positions"][0]["unrealised"], "19")
        self.assertAlmostEqual(sum(p["weight"] for p in v["positions"]), 1)
        self.assertIsNone(ledger.valuation(c, "Main", "2024-01-03")["total"])
        c.close()

    def test_technical_on_linear_series(self):
        r = [dict(value=i, open=i, high=i + 0.5, low=i - 0.5) for i in range(1, 61)]
        t = analytics.technical(r)
        self.assertAlmostEqual(t["rsi14"], 100)
        self.assertAlmostEqual(t["sma20"], 50.5)
        self.assertAlmostEqual(t["ema20"], 50.5)
        self.assertAlmostEqual(t["macd"], 7)
        self.assertAlmostEqual(t["signal9"], 7)
        self.assertGreater(t["upper_band"], 50.5)
        self.assertLess(t["lower_band"], 50.5)

    def test_atomic_csv_pattern(self):
        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(
            (Path(__file__).resolve().parents[1] / "migrations/002.sql").read_text()
        )
        base = dict(
            book="Main",
            currency="GBP",
            symbol="A",
            day="2024-01-01",
            quantity="2",
            price="10",
            fee="0",
        )
        with self.assertRaises(ValueError), c:
            c.execute("BEGIN IMMEDIATE")
            ledger.append(c, dict(base, id=str(uuid4()), side="buy"))
            ledger.append(c, dict(base, id=str(uuid4()), side="sell", quantity="3"))
        self.assertEqual(ledger.report(c)["entries"], [])
        c.close()
