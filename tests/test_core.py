import json
import threading
import unittest
from decimal import Decimal as D
from urllib.request import urlopen
from bobby.core import Config, Engine, Quote, replay, synthetic
from bobby.__main__ import make_server


def cfg(**kwargs):
    return Config(D("10000"), D("200"), D("500"), **kwargs)


class CoreTests(unittest.TestCase):
    def test_seed_and_replay(self):
        self.assertEqual(list(synthetic(4, 10)), list(synthetic(4, 10)))
        self.assertEqual(replay(cfg()).snapshot(), replay(cfg()).snapshot())
        self.assertGreater(len(replay(cfg()).trades), 0)

    def test_long_costs(self):
        e = Engine(cfg())
        e.ingest(Quote(0, "MES", 100, 101))
        self.assertTrue(e.open("MES", 1))
        self.assertEqual(e.balance, D("9999.60"))
        e.ingest(Quote(1, "MES", 107, 108))
        e.close()
        t = e.trades[0]
        self.assertEqual(t["entry_ticks"], 102)
        self.assertEqual(t["exit_ticks"], 106)
        self.assertEqual(t["spread_slippage_gbp"], D("3"))
        self.assertEqual(t["net_gbp"], D("3.20"))
        self.assertEqual(e.balance, D("10003.20"))

    def test_short_costs(self):
        e = Engine(cfg())
        e.ingest(Quote(0, "MNQ", 100, 101))
        e.open("MNQ", -1)
        e.ingest(Quote(1, "MNQ", 90, 91))
        e.close()
        self.assertEqual(e.trades[0]["net_gbp"], D("2.00"))

    def test_reconciliation(self):
        e = replay(cfg())
        self.assertIsNone(e.position)
        self.assertEqual(e.balance, e.cfg.capital+sum(t["net_gbp"] for t in e.trades))
        self.assertEqual(e.balance, e.equity())

    def test_position_limit_and_kill(self):
        e = Engine(cfg())
        e.ingest(Quote(0, "MES", 100, 101))
        e.ingest(Quote(0, "MNQ", 100, 101))
        self.assertTrue(e.open("MES", 1))
        self.assertFalse(e.open("MNQ", -1))
        e.halt()
        self.assertIsNone(e.position)
        self.assertTrue(e.halted)
        self.assertFalse(e.open("MES", 1))

    def test_margin_and_headroom(self):
        e = Engine(Config(D("100"), D("10"), D("20")))
        e.ingest(Quote(0, "MES", 100, 101))
        self.assertFalse(e.open("MES", 1))
        e = Engine(Config(D("10000"), D("1"), D("20")))
        e.ingest(Quote(0, "MES", 100, 101))
        self.assertFalse(e.open("MES", 1))

    def test_loss_halt(self):
        e = Engine(Config(D("10000"), D("10"), D("50")))
        e.ingest(Quote(0, "MES", 100, 101))
        e.open("MES", 1)
        e.ingest(Quote(1, "MES", 80, 81))
        self.assertTrue(e.halted)
        self.assertIsNone(e.position)
        self.assertLess(e.balance, D("9990"))

    def test_drawdown_halt(self):
        e = Engine(Config(D("10000"), D("200"), D("10")))
        e.ingest(Quote(0, "MES", 100, 101))
        e.open("MES", 1)
        e.ingest(Quote(1, "MES", 120, 121))
        e.ingest(Quote(2, "MES", 105, 106))
        self.assertTrue(e.halted)
        self.assertIsNone(e.position)

    def test_stale_quote_deferred_flatten(self):
        e = Engine(cfg())
        e.ingest(Quote(0, "MES", 100, 101))
        e.open("MES", 1)
        e.ingest(Quote(3, "MNQ", 100, 101))
        self.assertTrue(e.halted)
        self.assertIsNotNone(e.position)
        self.assertIsNone(e.equity())
        e.ingest(Quote(4, "MES", 99, 100))
        self.assertIsNone(e.position)
        self.assertTrue(e.halted)

    def test_invalid_quote(self):
        e = Engine(cfg())
        e.ingest(Quote(0, "MES", 100, 101))
        with self.assertRaises(ValueError):
            e.ingest(Quote(0, "MES", 100, 101))
        self.assertTrue(e.halted)
        self.assertFalse(e.open("MES", 1))

    def test_hold_limit(self):
        e = Engine(cfg(max_hold=2))
        e.ingest(Quote(0, "MES", 100, 101))
        e.open("MES", 1)
        e.ingest(Quote(1, "MES", 100, 101))
        e.ingest(Quote(2, "MES", 100, 101))
        self.assertEqual(e.trades[0]["reason"], "max holding time")

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            Config(D("0"), D("1"), D("1"))
        with self.assertRaises(ValueError):
            cfg(max_hold=61)

    def test_load_1000_round_trips(self):
        e = Engine(Config(D("100000"), D("50000"), D("50000")))
        for i in range(1000):
            e.ingest(Quote(i*2, "MES", 100, 101))
            self.assertTrue(e.open("MES", 1))
            e.ingest(Quote(i*2+1, "MES", 100, 101))
            self.assertTrue(e.close())
        self.assertEqual(len(e.trades), 1000)
        self.assertEqual(e.balance, D("96200.00"))

    def test_http(self):
        e = replay(cfg())
        with make_server(e, 0) as s:
            thread = threading.Thread(target=s.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{s.server_port}"
                with urlopen(base+"/api/state") as r:
                    payload = json.load(r)
                self.assertEqual(payload["balance_gbp"], str(e.balance))
                self.assertEqual(len(payload["trades"]), len(e.trades))
                with urlopen(base+"/") as r:
                    self.assertIn(b"SYNTHETIC PAPER REPLAY", r.read())
            finally:
                s.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
