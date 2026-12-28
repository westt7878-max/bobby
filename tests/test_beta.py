import unittest
from bobby.beta_drills import run_drills, SCENARIOS
from bobby.readiness import readiness

class BetaTests(unittest.TestCase):
    def test_five_operational_drills(self):
        report=run_drills()
        self.assertEqual([s["scenario"] for s in report["sessions"]],list(SCENARIOS))
        self.assertTrue(all(s["flat"] and s["reconciled"] and s["status"]=="pass" for s in report["sessions"]))
        self.assertEqual(report["genuine_live_sessions"],0)
        for s in report["sessions"]:
            print("M8 DRILL",s,flush=True)

    def test_readiness_not_live(self):
        r=readiness()
        self.assertEqual(r["operational_gate"],"blocked")
        self.assertEqual(r["real_order_routing"],"absent")
        self.assertEqual(r["verified_live_paper_sessions"],0)
        self.assertEqual(r["model_activation"],"disabled")
