import unittest
import tempfile
import subprocess
import sys
import base64
import sqlite3
import threading
from pathlib import Path
from decimal import Decimal as D
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from bobby.release import Guard, backup, supervise
from bobby.operations import Operations
from bobby.core import Config, replay
from bobby.__main__ import make_server
from bobby.execution import PaperEngine, Limits
from bobby.marketdata import QuoteEvent

class ReleaseTests(unittest.TestCase):
    def test_guard_and_dirty(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"state.sqlite"
            a=Guard(p)
            self.assertFalse(a.unclean)
            with self.assertRaises(BlockingIOError):Guard(p)
            a.close()
            b=Guard(p)
            self.assertTrue(b.unclean)
            b.close(clean=True)
            c=Guard(p)
            self.assertFalse(c.unclean)
            c.close(clean=True)

    def test_actual_process_crash(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"state.sqlite"
            code="from bobby.release import Guard; from bobby.operations import Operations; from decimal import Decimal as D; import os,sys; g=Guard(sys.argv[1]); a=Operations(D('10000'),D('200'),D('500'),sys.argv[1]); a.advance(21); os._exit(19)"
            child=subprocess.run([sys.executable,"-c",code,str(p)])
            self.assertEqual(child.returncode,19)
            e=replay(Config(D("10000"),D("200"),D("500")))
            with make_server(e,0,p,password="test-only-password-123456789") as server:
                t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                try:
                    import json
                    auth="Basic "+base64.b64encode(b"bobby:test-only-password-123456789").decode()
                    with urlopen(Request(f"http://127.0.0.1:{server.server_port}/api/execution",headers={"Authorization":auth})) as r:s=json.load(r)
                    self.assertEqual(s["step"],21)
                    self.assertTrue(s["halted"])
                    self.assertFalse(s["running"])
                    self.assertTrue(s["flatten_pending"])
                finally:server.shutdown();t.join()

    def test_backup_restore(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"a.sqlite"; b=Path(root)/"b.sqlite"; c=Path(root)/"c.sqlite"
            a=Operations(D("10000"),D("200"),D("500"),p)
            a.advance(21);a.stop();expected=a.snapshot();a.close()
            backup(p,b);backup(b,c)
            with self.assertRaises(FileExistsError):backup(p,b)
            restored=Operations(D("10000"),D("200"),D("500"),c)
            try:self.assertEqual(restored.snapshot(),expected)
            finally:restored.close()

    def test_supervisor(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(supervise([sys.executable,"-c","import time;time.sleep(5)"],Path(root)/"pulse",.2),70)

    def test_auth_and_headers(self):
        e=replay(Config(D("10000"),D("200"),D("500")))
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"a.sqlite"
            with self.assertRaises(ValueError):make_server(e,0,p)
            with make_server(e,0,p,password="test-only-password-123456789") as server:
                t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
                try:
                    base=f"http://127.0.0.1:{server.server_port}"
                    for path in ("/","/api/execution","/api/operations/report"):
                        with self.assertRaises(HTTPError) as err:urlopen(base+path)
                        self.assertEqual(err.exception.code,401)
                    auth="Basic "+base64.b64encode(b"bobby:test-only-password-123456789").decode()
                    with urlopen(Request(base+"/",headers={"Authorization":auth})) as r:
                        self.assertEqual(r.headers["X-Frame-Options"],"DENY")
                        self.assertIn(b"Command Centre",r.read())
                    with self.assertRaises(HTTPError) as err:urlopen(Request(base+"/api/execution/stop",method="POST",headers={"Authorization":auth}))
                    self.assertEqual(err.exception.code,403)
                finally:server.shutdown();t.join()

    def test_high_resolution_load(self):
        e=PaperEngine(Limits(D("100000"),D("50000"),D("50000"),latency_ns=1))
        c="MESH6";base=1767225600*10**9
        for i in range(1000):
            n=base+i*100
            for offset in (0,):
                e.ingest(QuoteEvent(c,n+offset,n+offset,i*3,24000,24001,1,1,"load","synthetic"))
            self.assertIsNotNone(e.submit(c,1,1))
            e.ingest(QuoteEvent(c,n+1,n+1,i*3+1,24000,24001,1,1,"load","synthetic"))
            self.assertIsNotNone(e.submit(c,-1,1,True))
            e.ingest(QuoteEvent(c,n+2,n+2,i*3+2,24000,24001,1,1,"load","synthetic"))
        self.assertEqual(e.position,0)
        self.assertEqual(len([j for j in e.journal if j["event"]=="fill"]),2000)
        self.assertEqual(e.cash,D("96200.00"))

if __name__=="__main__":unittest.main()
