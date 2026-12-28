import unittest
import json
import re
import threading
from decimal import Decimal as D
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from bobby.execution import PaperEngine, Limits, opportunity, NS
from bobby.marketdata import QuoteEvent
from bobby.core import Config, replay
from bobby.__main__ import make_server

BASE=1767225600*NS
C="MESH6"

def quote(t,bid=24000,size=1,kind="synthetic"):
    return QuoteEvent(C,BASE+t,BASE+t,t,bid,bid+1,size,size,"fixture",kind)

def engine(**kw):
    return PaperEngine(Limits(D("10000"),D("200"),D("500"),**kw))

class ExecutionTests(unittest.TestCase):
    def test_score_and_abstention(self):
        e=engine()
        p={"long_ticks":8,"short_ticks":-2,"observations":100}
        self.assertEqual(opportunity(p,C,e.limits)[0],1)
        self.assertEqual(opportunity(dict(p,observations=1),C,e.limits)[0],0)
        self.assertEqual(opportunity(dict(p,long_ticks=1),C,e.limits)[0],0)

    def test_latency_and_cost_reconciliation(self):
        e=engine();e.ingest(quote(0));o=e.submit(C,1,1)
        e.ingest(quote(49_999_999));self.assertEqual(o.status,"pending")
        e.ingest(quote(50_000_000));self.assertEqual(o.status,"filled")
        self.assertEqual(e.cash,D("9999.60"))
        e.submit(C,-1,1,True);e.ingest(quote(100_000_000,24007))
        self.assertEqual(e.position,0);self.assertEqual(e.cash,D("10003.20"))

    def test_partial_and_cancel(self):
        e=engine(max_qty=3);e.ingest(quote(0));o=e.submit(C,1,3)
        e.ingest(quote(50_000_000));self.assertEqual((o.status,o.remaining,e.position),("partial",2,1))
        e.ingest(quote(60_000_000));self.assertEqual(e.position,2)
        e.cancel(o);self.assertEqual(o.status,"cancelled")
        self.assertIsNone(e.submit(C,1,1))
        x=e.submit(C,-1,2,True);e.ingest(quote(110_000_000));self.assertEqual(x.status,"partial")
        e.ingest(quote(120_000_000));self.assertEqual(e.position,0)

    def test_expiry(self):
        e=engine();e.ingest(quote(0));o=e.submit(C,1,1)
        e.ingest(quote(2*NS));self.assertEqual(o.status,"expired");self.assertEqual(e.position,0)

    def test_emergency_stop_pending(self):
        e=engine();e.ingest(quote(0));o=e.submit(C,1,1);e.halt()
        self.assertEqual(o.status,"cancelled");self.assertIsNone(e.submit(C,1,1))
        e.ingest(quote(NS));self.assertEqual(e.position,0)

    def test_emergency_stop_open(self):
        e=engine();e.ingest(quote(0));e.submit(C,1,1);e.ingest(quote(50_000_000))
        e.halt();self.assertTrue(e.snapshot()["flatten_pending"])
        e.ingest(quote(100_000_000));self.assertEqual(e.position,0)
        self.assertTrue(e.halted)

    def test_loss_and_holding(self):
        e=PaperEngine(Limits(D("10000"),D("10"),D("100")))
        e.ingest(quote(0));e.submit(C,1,1);e.ingest(quote(50_000_000))
        e.ingest(quote(100_000_000,23980));self.assertTrue(e.halted)
        e.ingest(quote(150_000_000,23980));self.assertEqual(e.position,0)
        e=engine(hold_ns=NS);e.ingest(quote(0));e.submit(C,1,1);e.ingest(quote(50_000_000))
        e.ingest(quote(1_050_000_000));self.assertTrue(e.halted)

    def test_provenance_and_order(self):
        e=engine();e.ingest(quote(0))
        with self.assertRaises(ValueError):e.ingest(quote(1,kind="historical"))
        self.assertTrue(e.halted)
        e=engine();e.ingest(quote(2))
        with self.assertRaises(ValueError):e.ingest(quote(1))
        self.assertTrue(e.halted)

    def test_risk_gate(self):
        e=engine();e.ingest(quote(0));self.assertIsNone(e.submit(C,1,2))
        self.assertIsNone(e.submit(C,-1,1,True))
        o=e.submit(C,1,1);self.assertIsNone(e.submit(C,1,1))
        self.assertEqual(o.status,"pending")

    def test_duplicate_does_not_fill_twice(self):
        e=engine(max_qty=2);e.ingest(quote(0));o=e.submit(C,1,2)
        q=quote(50_000_000);e.ingest(q);e.ingest(q)
        self.assertEqual((o.remaining,e.position),(1,1))

    def test_http_controls(self):
        legacy=replay(Config(D("10000"),D("200"),D("500")))
        with make_server(legacy,0) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                base=f"http://127.0.0.1:{server.server_port}"
                with urlopen(base+"/execution") as r:page=r.read().decode()
                token=re.search(r'const token="([a-f0-9]+)"',page).group(1)
                with self.assertRaises(HTTPError) as err:
                    urlopen(Request(base+"/api/execution/stop",method="POST"))
                self.assertEqual(err.exception.code,403)
                def post(path):
                    with urlopen(Request(base+path,method="POST",headers={"X-Bobby-Token":token})) as r:return json.load(r)
                self.assertEqual(post("/api/execution/run")["step"],100)
                self.assertTrue(post("/api/execution/stop")["halted"])
                self.assertTrue(post("/api/execution/run")["halted"])
                with urlopen(base+"/api/execution") as r:self.assertTrue(json.load(r)["halted"])
            finally:
                server.shutdown();thread.join()

if __name__=="__main__":unittest.main()
