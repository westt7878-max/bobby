import unittest
import json
import tempfile
import threading
from dataclasses import replace
from decimal import Decimal
from urllib.request import urlopen
from bobby.marketdata import QuoteEvent
from bobby.intelligence import FeatureEngine, NS, HORIZONS, labels, split, train, evaluate, agents
from bobby.registry import Registry
from bobby.research_demo import demo
from bobby.core import Config, replay
from bobby.__main__ import make_server

BASE=1767225600*NS


def events(seconds=300):
    for t in range(seconds):
        for i,c in enumerate(("MESH6","MNQH6")):
            n=BASE+t*NS+i
            p=(24000 if i==0 else 80000)+t%13
            yield QuoteEvent(c,n,n,t*2+i,p,p+1,4+t%3,6,"test","synthetic")


def features(seconds=300):
    e=FeatureEngine()
    return [f for q in events(seconds) if (f:=e.push(q)) is not None]


def rows(horizon=5):
    return labels([f for f in features() if f.contract=="MESH6"],horizon)


class IntelligenceTests(unittest.TestCase):
    def test_causal_prefix(self):
        prefix=features(40)
        self.assertEqual(prefix,features(80)[:len(prefix)])

    def test_reject_mixed_provenance(self):
        e=FeatureEngine()
        q=next(events())
        e.push(q)
        with self.assertRaises(ValueError):
            e.push(replace(q,kind="historical"))

    def test_warmup_and_cross_freshness(self):
        e=FeatureEngine()
        qs=list(events(10))
        for q in qs[:10]:
            self.assertIsNone(e.push(q))
        result=[e.push(q) for q in qs[10:]]
        self.assertTrue(any(f is not None for f in result))
        self.assertIsNone(e.push(replace(qs[-2],event_ns=BASE+30*NS,recv_ns=BASE+30*NS)))

    def test_label_prices_and_horizons(self):
        fs=features()
        lookup={(f.contract,f.timestamp):f for f in fs}
        for h in HORIZONS:
            for r in labels(fs,h):
                self.assertGreaterEqual(r.end-r.feature.timestamp,h*NS)
                q=lookup[(r.feature.contract,r.end)]
                self.assertEqual(r.long_ticks,q.bid-r.feature.ask)
                self.assertEqual(r.short_ticks,r.feature.bid-q.ask)

    def test_purge_embargo(self):
        a,b=split(rows(),BASE+120*NS)
        self.assertTrue(a and b)
        self.assertLess(max(r.end for r in a),BASE+120*NS)
        self.assertGreaterEqual(min(r.feature.timestamp for r in b),BASE+180*NS)

    def test_model_metrics_and_probability(self):
        a,b=split(rows(),BASE+120*NS)
        m=train(a,0,5)
        p=m.predict(b[0].feature)
        self.assertGreaterEqual(evaluate(m,b)["rmse_ticks"],0)
        for key in ("long_positive_probability","short_positive_probability"):
            self.assertTrue(0<=p[key]<=1)
        self.assertEqual(sum(m.counts),len(a))

    def test_train_guards(self):
        a,b=split(rows(),BASE+120*NS)
        with self.assertRaises(ValueError):
            train([],0,5)
        with self.assertRaises(ValueError):
            train(a,0,15)
        with self.assertRaises(ValueError):
            train(a+[replace(a[0],feature=replace(a[0].feature,kind="historical"))],0,5)

    def test_registry_and_comparison(self):
        a,b=split(rows(),BASE+120*NS)
        with tempfile.TemporaryDirectory() as root:
            reg=Registry(root)
            x=reg.register(train(a,0,5),a,b,dataset_id="fixture")
            y=reg.register(train(a,1,5),a,b,dataset_id="fixture")
            self.assertEqual(x,reg.register(train(a,0,5),a,b,dataset_id="fixture"))
            self.assertEqual(reg.read(x)["status"],"research_only")
            self.assertFalse(reg.compare(x,y)["live_eligible"])
            z=reg.register(train(a,1,5),a,b,dataset_id="other")
            with self.assertRaises(ValueError):
                reg.compare(x,z)
            with self.assertRaises(ValueError):
                reg.register(train(a,0,5),a,a,dataset_id="fixture")
            (reg.root/(x+".json")).write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                reg.read(x)

    def test_seven_agents(self):
        f=features(40)[-1]
        result=agents(f)
        self.assertEqual(len({a["agent"] for a in result}),7)
        self.assertEqual(result[-1]["promotion"],"disabled")
        self.assertTrue(result[-2]["assumed"])

    def test_demo_reproducible(self):
        a=demo()
        self.assertEqual(a,demo())
        self.assertEqual(len(a["models"]),16)
        self.assertEqual(len(a["comparisons"]),12)
        self.assertEqual(a["execution"],"disabled")
        self.assertEqual(a["genuine_data"],"blocked")

    def test_dashboard_endpoints(self):
        e=replay(Config(Decimal("10000"),Decimal("200"),Decimal("500")))
        with make_server(e,0) as s:
            t=threading.Thread(target=s.serve_forever,daemon=True)
            t.start()
            try:
                base=f"http://127.0.0.1:{s.server_port}"
                with urlopen(base+"/intelligence") as r:
                    self.assertIn(b"Model registry",r.read())
                with urlopen(base+"/api/intelligence") as r:
                    data=json.load(r)
                self.assertEqual(len(data["agents"]),7)
                self.assertEqual(data["execution"],"disabled")
            finally:
                s.shutdown()
                t.join()


if __name__=="__main__":
    unittest.main()
