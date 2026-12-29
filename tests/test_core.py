import io
import json
import math
import os
import statistics
import tempfile
import threading
import time
import unittest
import uuid
from unittest.mock import patch
from urllib import request, error

import analytics as a
import engine, ledger, providers, app, research


class Maths(unittest.TestCase):
    def test_black_scholes_reference(self):
        # S=K=100, sigma=.2, T=1, r=.05: independent standard normal CDF values.
        o = a.option(100, 100, 1, 0.05, 0.2)
        self.assertAlmostEqual(o["call"], 10.450583572185565)
        self.assertAlmostEqual(o["put"], 5.573526022256971)
        self.assertAlmostEqual(o["call"] - o["put"], 100 - 100 * math.exp(-0.05))

    def test_dcf_perpetuity(self):
        d = a.dcf(10, 0, 0.1, 0, 5, 20, 2)
        self.assertAlmostEqual(d["per_share"], 40)
        with self.assertRaises(ValueError):
            a.dcf(10, 0.1, 0.03, 0.04, 3, 5, 10)

    def test_bond_par_and_derivatives(self):
        def price(y):
            return a.bond(100, 0.04, y, 10, 2)["price"]

        b = a.bond(100, 0.04, 0.04, 10, 2)
        self.assertAlmostEqual(b["price"], 100)
        h = 0.00001
        self.assertAlmostEqual(
            (price(0.04 - h) - price(0.04 + h)) / (2 * h * 100),
            b["modified_duration"],
            places=6,
        )
        self.assertAlmostEqual(
            (price(0.04 - h) + price(0.04 + h) - 200) / (100 * h * h),
            b["convexity"],
            places=4,
        )

    def test_drawdown_vol(self):
        r = a.analyse([{"value": v} for v in (100, 120, 90)], 252)
        self.assertAlmostEqual(r["drawdown"], -0.25)
        self.assertAlmostEqual(
            r["volatility"], statistics.stdev([0.2, -0.25]) * math.sqrt(252)
        )

    def test_backtest_fills(self):
        rows = [dict(open=v, value=v) for v in (10, 11, 12, 20, 10)]
        out = a.backtest(rows, 2, 100)
        self.assertAlmostEqual(out["net_return"], 0.99**2 * 10 / 12 - 1)
        self.assertEqual(out["one_way_trades"], 2)

    def test_pair_matching(self):
        rows = [dict(date=str(i), value=x) for i, x in enumerate((1, 3, 2, 4, 1, 3, 5))]
        b = [v for i, v in enumerate(rows) if i != 2]
        out = a.correlation(rows, b)
        self.assertEqual(out["intervals"], 4)
        self.assertAlmostEqual(out["pearson"], 1)


class Validation(unittest.TestCase):
    def test_fx_alignment(self):
        raw = b"CURRENCY_DENOM,FREQ,EXR_TYPE,CURRENCY,TIME_PERIOD,OBS_VALUE\nEUR,D,SP00,USD,2024-01-01,1.2\nEUR,D,SP00,GBP,2024-01-01,0.8\nEUR,D,SP00,USD,2024-01-02,1.22\n"
        rows = providers.decode("GBPUSD", raw)
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["value"], 1.5)

    def test_invalid_observations(self):
        for val in ["nan", "inf", "-inf"]:
            with self.assertRaises(ValueError):
                providers.number(val)
        with self.assertRaises(ValueError):
            providers.normalize([dict(date="a", value=1), dict(date="a", value=2)])
        with self.assertRaises(ValueError):
            providers.daily("2099-01-01")

    def test_invalid_candle(self):
        with self.assertRaises(ValueError):
            providers.decode("BTCUSDT", b"[[0,10,9,8,12,10,86399999]]")

    def test_unfinished_candle(self):
        with self.assertRaises(ValueError):
            providers.decode(
                "BTCUSDT",
                json.dumps([[0, 10, 11, 8, 9, 1, time.time() * 1000 + 5000]]).encode(),
            )

    def test_registrant_mismatch(self):
        with self.assertRaises(ValueError):
            providers.decode("HSBA", b'{"cik":320193}')

    def test_missing_model(self):
        with (
            patch.dict(os.environ, {"ASTER_LOCAL_MODEL": ""}),
            self.assertRaisesRegex(ValueError, "unconfigured"),
        ):
            research.evidence("UK inflation")

    def test_guessed_model_source_rejected(self):
        with (
            patch.dict(os.environ, {"ASTER_LOCAL_MODEL": "test"}),
            patch("research.engine.CATALOG", {}),
            patch(
                "research.urllib.request.urlopen",
                return_value=io.BytesIO(
                    b'{"message":{"content":"{\\"ids\\":[\\"invented\\"]}"}}'
                ),
            ),
            self.assertRaisesRegex(ValueError, "invalid evidence"),
        ):
            research.evidence("UK inflation")


class State(unittest.TestCase):
    def setUp(self):
        from pathlib import Path

        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p = patch.object(engine, "ROOT", Path(self.temp.name))
        p.start()
        self.addCleanup(p.stop)
        engine.init()

    def trade(self, side, q, p, fee=0):
        return dict(
            book="Test",
            symbol="TEST",
            currency="GBP",
            day="2020-01-01",
            id=str(uuid.uuid4()),
            side=side,
            quantity=q,
            price=p,
            fee=fee,
        )

    def test_avg_cost_replay_and_rollback(self):
        buy = self.trade("buy", 2, 100, 2)
        with engine.db() as c:
            ledger.append(c, buy)
        with engine.db() as c:
            ledger.append(c, buy)
        with engine.db() as c:
            p = ledger.append(c, self.trade("sell", 1, 120, 1))["positions"][0]
        self.assertEqual(float(p["realised"]), 18)
        with self.assertRaises(ValueError), engine.db() as c:
            ledger.append(c, self.trade("sell", 2, 150))
        with engine.db() as c:
            self.assertEqual(len(ledger.report(c)["entries"]), 2)

    def test_conflicting_replay(self):
        buy = self.trade("buy", 2, 100)
        with engine.db() as c:
            ledger.append(c, buy)
        with self.assertRaises(ValueError), engine.db() as c:
            ledger.append(c, dict(buy, quantity=3))

    def test_alert_catchup_and_stale_cache(self):
        rows = [dict(date="2024-01-02", value=11), dict(date="2024-01-03", value=8)]
        with engine.db() as c:
            c.execute(
                "INSERT INTO alert(instrument,direction,threshold,created) VALUES('BTCUSDT','above',10,0)"
            )
        with (
            patch("engine.fetch", return_value=b""),
            patch("engine.decode", return_value=rows),
        ):
            engine.ingest(["BTCUSDT"])
            engine.ingest(["BTCUSDT"])
        with engine.db() as c:
            r = c.execute("SELECT * FROM alert").fetchone()
            self.assertEqual(r["seen"], "2024-01-02")
            self.assertEqual(r["observed"], 11)
        with patch("engine.fetch", side_effect=TimeoutError("isolated test")):
            engine.ingest(["BTCUSDT"])
        s = engine.snapshot("BTCUSDT")
        self.assertEqual(s["count"], 2)
        self.assertEqual(s["status"], "stale cache")

    def test_http_security(self):
        server = app.LocalServer(("127.0.0.1", 0), app.Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        with patch.object(app, "PORT", server.server_port):
            url = f"http://127.0.0.1:{server.server_port}"
            self.assertEqual(request.urlopen(url + "/api/series/GBPUSD").status, 200)
            for req, status in [
                (request.Request(url, headers={"Host": "example.com"}), 403),
                (request.Request(url + "/api/alerts", data=b"{}"), 403),
                (request.Request(url + "/../.env"), 404),
                (
                    request.Request(
                        url + "/api/model/dcf",
                        data=b"{}",
                        headers={"X-Aster-Token": app.TOKEN},
                    ),
                    400,
                ),
            ]:
                with self.assertRaises(error.HTTPError) as e:
                    request.urlopen(req)
                self.assertEqual(e.exception.code, status)


if __name__ == "__main__":
    unittest.main()
