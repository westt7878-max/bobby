import unittest
import tempfile
import sqlite3
from contextlib import closing
import json
import re
import threading
from pathlib import Path
from decimal import Decimal as D
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from bobby.operations import Operations, MAX_STEPS
from bobby.core import Config, replay
from bobby.__main__ import make_server

def ops(path=":memory:",**kw):
    return Operations(D("10000"),D("200"),D("500"),path,**kw)

class OperationsTests(unittest.TestCase):
    def test_restart_and_journal(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path)
            a.advance(21)
            a.advance(10)
            before=a.snapshot()
            self.assertTrue(before["journal"])
            a.close()
            b=ops(path)
            try:
                self.assertEqual(before,b.snapshot())
                self.assertFalse(b.running)
                self.assertEqual(b.db.execute("SELECT COUNT(*) FROM journal").fetchone()[0],len(before["journal"]))
            finally:b.close()

    def test_persistent_halt_with_pending_flatten(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path)
            a.advance(21)
            self.assertEqual(a.snapshot()["position"],1)
            self.assertTrue(a.stop()["flatten_pending"])
            a.close()
            b=ops(path)
            try:
                self.assertTrue(b.snapshot()["halted"])
                with self.assertRaises(ValueError):b.start()
                self.assertEqual(b.advance(1)["position"],0)
                self.assertTrue(b.snapshot()["halted"])
            finally:b.close()

    def test_scheduler_ticks_and_pause(self):
        a=ops(clock=lambda:10)
        try:
            self.assertFalse(a.running)
            a.start();a.tick();self.assertEqual(a.snapshot()["step"],1)
            a.pause();a.tick();self.assertEqual(a.snapshot()["step"],1)
        finally:a.close()

    def test_watchdog_persists(self):
        now=[0]
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path,clock=lambda:now[0])
            a.start();now[0]=4;a.tick()
            self.assertTrue(a.snapshot()["halted"]);self.assertFalse(a.running)
            self.assertEqual(a.snapshot()["reason"],"wall clock watchdog")
            a.close()
            b=ops(path)
            try:self.assertTrue(b.snapshot()["halted"])
            finally:b.close()

    def test_full_session_report(self):
        a=ops()
        try:
            for _ in range(7):a.advance(100)
            s=a.snapshot();r=s["report"]
            self.assertEqual(s["step"],MAX_STEPS)
            self.assertTrue(r["complete"]);self.assertEqual(r["position"],0)
            self.assertTrue(r["reconciled"])
            self.assertEqual(D(r["cash_gbp"]),D("10000")+D(r["realized_gbp"])-D(r["fees_gbp"]))
            self.assertEqual(json.loads(a.db.execute("SELECT payload FROM reports").fetchone()[0]),r)
        finally:a.close()

    def test_corrupt_journal_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path);a.advance(25);a.close()
            with closing(sqlite3.connect(path)) as db, db:db.execute("UPDATE journal SET payload='bad' WHERE id=0")
            with self.assertRaises(ValueError):ops(path)

    def test_config_mismatch(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path);a.close()
            with self.assertRaises(ValueError):Operations(D("5000"),D("200"),D("500"),path)

    def test_concurrent_write_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path);b=ops(path)
            try:
                a.advance(1)
                with self.assertRaises(ValueError):b.advance(1)
                self.assertTrue(b.snapshot()["halted"]);self.assertTrue(b.fault)
            finally:a.close();b.close()

    def test_checkpoint_corruption(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"test.sqlite"
            a=ops(path);a.advance(1);a.close()
            with closing(sqlite3.connect(path)) as db, db:db.execute("UPDATE commands SET digest='bad'")
            with self.assertRaises(ValueError):ops(path)

    def test_http_admin(self):
        e=replay(Config(D("10000"),D("200"),D("500")))
        with make_server(e,0) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                base=f"http://127.0.0.1:{server.server_port}"
                with urlopen(base+"/") as r:page=r.read().decode()
                self.assertIn("Command Centre",page)
                token=re.search(r'token="([a-f0-9]+)"',page).group(1)
                def post(p,headers=None):
                    with urlopen(Request(base+p,method="POST",headers=headers or {"X-Bobby-Token":token})) as r:return json.load(r)
                with self.assertRaises(HTTPError) as err:post("/api/operations/start",{"X-Bobby-Token":"bad"})
                self.assertEqual(err.exception.code,403)
                self.assertTrue(post("/api/operations/start")["running"])
                self.assertFalse(post("/api/operations/pause")["running"])
                self.assertTrue(post("/api/execution/stop")["halted"])
                with self.assertRaises(HTTPError) as err:post("/api/operations/start")
                self.assertEqual(err.exception.code,409)
                with urlopen(base+"/api/operations/report") as r:self.assertTrue(json.load(r)["reconciled"])
            finally:server.shutdown();t.join()

if __name__=="__main__":unittest.main()
