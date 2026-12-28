import unittest
import json
import threading
from urllib.request import urlopen
from bobby.core import Config, replay
from bobby.__main__ import make_server
from decimal import Decimal as D
from bobby.backtest import (Experiment, fixture, session_features, folds,
    purged_training, run_session, summarize, bootstrap_sessions, experiment, STRATEGIES)
from bobby.intelligence import labels

class BacktestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg=Experiment(sessions=8,seconds=180,bootstrap_draws=100)
        cls.data=fixture(cls.cfg)
        cls.report=experiment(cls.cfg)

    def test_fixture_reproducibility(self):
        self.assertEqual(self.data,fixture(self.cfg))
        self.assertEqual(len(self.data),8)
        self.assertTrue(all(q.kind=="synthetic" for s in self.data for q in s))

    def test_splits(self):
        f,h=folds(8)
        self.assertEqual(h,(6,7))
        self.assertEqual(len(f),3)
        for train,valid in f:
            self.assertLess(max(train),min(valid))
            self.assertFalse(set(train+valid)&set(h))

    def test_purge(self):
        rows=labels(session_features(self.data[0]),15)
        cutoff=self.data[0][100].recv_ns
        kept=purged_training(rows,cutoff,0)
        self.assertTrue(kept)
        self.assertTrue(all(r.end<cutoff for r in kept))
        self.assertLessEqual(len(purged_training(rows,cutoff)),len(kept))

    def test_no_trade(self):
        result=run_session(self.data[0],"no_trade",{},self.cfg,1,1)
        self.assertEqual(result["pnl"],0)
        self.assertEqual(result["trades"],[])
        self.assertEqual(result["fees"],0)

    def test_cost_reconciliation(self):
        result=run_session(self.data[0],"random",{},self.cfg,1,1)
        self.assertGreater(len(result["trades"]),0)
        self.assertAlmostEqual(sum(result["trades"]),result["pnl"])
        self.assertAlmostEqual(result["gross_fill_pnl"]-result["fees"],result["pnl"])

    def test_stress_parameters(self):
        results=[run_session(self.data[0],"random",{},self.cfg,m,1) for m in (1,1.5,2)]
        self.assertEqual([r["slip_ticks"] for r in results],[1,2,2])
        self.assertGreater(results[2]["fees"],results[0]["fees"])

    def test_bootstrap_complete_sessions(self):
        a=bootstrap_sessions([2,-1],100,42)
        self.assertEqual(a,bootstrap_sessions([2,-1],100,42))
        self.assertEqual(a["sessions"],2)
        self.assertGreaterEqual(a["p025"],-2)
        self.assertLessEqual(a["p975"],4)

    def test_metrics_undefined(self):
        r=run_session(self.data[0],"no_trade",{},self.cfg,1,1)
        m=summarize([r],self.cfg.capital,100,1)
        self.assertIsNone(m["profit_factor"])
        self.assertIsNone(m["expectancy_gbp"])
        self.assertIsNone(m["session_sharpe_unannualized"])
        self.assertEqual(m["max_drawdown"],0)

    def test_report_matrix(self):
        for split in ("validation","holdout"):
            rows=self.report[split]
            self.assertEqual(len(rows),24)
            self.assertEqual({r["strategy"] for r in rows},set(STRATEGIES))
            self.assertEqual({r["cost_multiplier"] for r in rows},{1,1.5,2})
            self.assertTrue(all(r["sessions"]==(3 if split=="validation" else 2) for r in rows))
        self.assertEqual(self.report["genuine_data"],"blocked")

    def test_reproducible_report(self):
        self.assertEqual(self.report,experiment(self.cfg))

    def test_research_http(self):
        e=replay(Config(D("10000"),D("200"),D("500")))
        with make_server(e,0) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                base=f"http://127.0.0.1:{server.server_port}"
                with urlopen(base+"/research",timeout=30) as r:
                    self.assertIn(b"Research Laboratory",r.read())
                with urlopen(base+"/api/research",timeout=60) as r:
                    report=json.load(r)
                self.assertEqual(report["mode"],"SYNTHETIC RESEARCH ONLY")
                self.assertEqual(len(report["validation"]),24)
            finally:
                server.shutdown();thread.join()

    def test_configuration_guard(self):
        with self.assertRaises(ValueError):Experiment(sessions=7)
        with self.assertRaises(ValueError):Experiment(horizon=10)
        with self.assertRaises(ValueError):Experiment(capital=D("0"))

if __name__=="__main__":unittest.main()
