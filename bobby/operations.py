"""Single-process durable synthetic operations. Never connects to a broker."""
import sqlite3
import json
import hashlib
import time
from pathlib import Path
from threading import RLock, Event, Thread
from .execution_ui import Session

MAX_STEPS=600
SCHEMA=1

def encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),default=str,allow_nan=False)

class Operations:
    def __init__(self,capital,loss,drawdown,path=":memory:",*,clock=time.monotonic):
        self.lock=RLock()
        self.clock=clock
        self.config=encode({"capital":capital,"loss":loss,"drawdown":drawdown,"schema":SCHEMA})
        self.session=Session(capital,loss,drawdown)
        self.running=False
        self.fault=None
        self.last_tick=None
        self.closed=False
        self.worker=None
        self.shutdown=Event()
        if path!=":memory:":
            Path(path).parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(path,check_same_thread=False,timeout=5)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY, action TEXT NOT NULL, count INTEGER NOT NULL, digest TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
        """)
        row=self.db.execute("SELECT config FROM meta WHERE id=1").fetchone()
        if row is None:
            with self.db:self.db.execute("INSERT INTO meta VALUES(1,?)",(self.config,))
        elif row[0]!=self.config:
            self.db.close()
            raise ValueError("database configuration/schema mismatch; do not reset existing state")
        try:
            self.recover()
        except Exception:
            self.db.close()
            raise

    def digest(self):
        return hashlib.sha256(encode(self.session.snapshot()).encode()).hexdigest()

    def apply(self,action,count):
        if action=="advance":
            if not 1<=count<=100 or self.session.step+count>MAX_STEPS:
                raise ValueError("invalid advance")
            self.session.advance(count)
        elif action=="stop":
            if count!=0:raise ValueError("invalid stop")
            self.session.stop()
        elif action=="finish":
            if count!=0:raise ValueError("invalid finish")
            self.session.engine.halt("session complete")
        elif action=="watchdog":
            if count!=0:raise ValueError("invalid watchdog")
            self.session.engine.halt("wall clock watchdog")
        else:raise ValueError("unknown command")

    def recover(self):
        """Replay committed commands and verify checkpoint and complete audit journal."""
        for _,action,count,digest in self.db.execute("SELECT * FROM commands ORDER BY id"):
            self.apply(action,count)
            if self.digest()!=digest:raise ValueError("checkpoint integrity mismatch")
        saved=self.db.execute("SELECT id,payload FROM journal ORDER BY id").fetchall()
        expected=[(i,encode(j)) for i,j in enumerate(self.session.engine.journal)]
        if saved!=expected:raise ValueError("journal reconciliation failed")
        # Restart never automatically resumes the scheduler.
        self.running=False
        self.command_count=self.db.execute("SELECT COUNT(*) FROM commands").fetchone()[0]

    def report(self):
        s=self.session.snapshot()
        fills=[j for j in s["journal"] if j["event"]=="fill"]
        from decimal import Decimal as D
        fees=sum((D(j["fee_gbp"]) for j in fills),D(0))
        gross=sum((D(j["realized_gbp"]) for j in fills),D(0))
        if s["cash_gbp"]!=self.session.engine.limits.capital+gross-fees:
            raise ValueError("cash reconciliation failed")
        return {"mode":"SYNTHETIC ONLY","step":s["step"],"cash_gbp":str(s["cash_gbp"]),
                "equity_gbp":None if s["equity_gbp"] is None else str(s["equity_gbp"]),
                "realized_gbp":str(gross),"fees_gbp":str(fees),"net_cash_change_gbp":str(gross-fees),
                "fills":len(fills),"position":s["position"],"halted":s["halted"],
                "reason":s["reason"],"reconciled":True,
                "complete":s["step"]>=MAX_STEPS and not s["position"] and not self.session.engine.active()}

    def commit(self,action,count=0):
        # Serialized in-process. On any failed write, fail closed until restart.
        if self.fault or self.closed:raise RuntimeError("operations unavailable")
        before=len(self.session.engine.journal)
        try:
            self.apply(action,count)
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if self.db.execute("SELECT COUNT(*) FROM commands").fetchone()[0]!=self.command_count:
                    raise ValueError("concurrent writer detected")
                self.db.execute("INSERT INTO commands(action,count,digest) VALUES(?,?,?)",(action,count,self.digest()))
                self.db.executemany("INSERT INTO journal VALUES(?,?)",[(i,encode(j)) for i,j in enumerate(self.session.engine.journal[before:],before)])
                r=self.report()
                if r["complete"]:
                    self.db.execute("INSERT OR REPLACE INTO reports VALUES(1,?)",(encode(r),))
            self.command_count+=1
        except Exception:
            self.running=False
            self.fault="state write or execution failed; restart and reconcile"
            self.session.engine.halt(self.fault)
            raise

    def advance(self,count=1):
        with self.lock:
            if type(count) is not int or not 1<=count<=100:raise ValueError("invalid advance")
            remaining=MAX_STEPS-self.session.step
            # Reserve the final ten steps for reductions and pending fill processing.
            if self.session.step<MAX_STEPS-10 and count>MAX_STEPS-10-self.session.step:
                count=MAX_STEPS-10-self.session.step
            elif self.session.step>=MAX_STEPS-10 and not self.session.engine.halted:
                self.commit("finish")
            if remaining and count:
                self.commit("advance",min(count,remaining))
            if self.session.step>=MAX_STEPS:
                self.running=False
            self.last_tick=self.clock()
            return self.snapshot()

    def stop(self):
        with self.lock:
            self.running=False
            if not self.session.engine.halted:self.commit("stop")
            return self.snapshot()

    def start(self):
        with self.lock:
            if self.fault or self.closed or self.session.engine.halted or self.session.step>=MAX_STEPS:
                raise ValueError("session cannot start")
            self.running=True
            self.last_tick=self.clock()
            return self.snapshot()

    def pause(self):
        with self.lock:
            self.running=False
            return self.snapshot()

    def tick(self):
        with self.lock:
            if self.running and not self.fault:
                if self.last_tick is not None and self.clock()-self.last_tick>3:
                    self.running=False
                    self.commit("watchdog")
                else:self.advance(1)

    def launch(self):
        with self.lock:
            if self.worker is not None:return
            def loop():
                while not self.shutdown.wait(.1):
                    try:self.tick()
                    except Exception:
                        with self.lock:
                            self.running=False
                            if not self.fault:self.fault="scheduler failed; restart and reconcile"
            self.worker=Thread(target=loop,daemon=True,name="bobby-synthetic-scheduler")
            self.worker.start()

    def snapshot(self):
        with self.lock:
            s=self.session.snapshot()
            s.update(release="0.6.0-alpha",running=self.running,fault=self.fault,
                     max_steps=MAX_STEPS,report=self.report(),
                     data_health={"source":"synthetic fixture","genuine_feed":"blocked","quotes":self.session.step*2},
                     model_health={"mode":"research only","validated_models":0,"promotion":"disabled"},
                     warning="Synthetic fixture only. Halt remains latched across restart. Advance manually to process pending reductions.")
            return s

    def close(self):
        self.shutdown.set()
        if self.worker is not None:self.worker.join()
        with self.lock:
            if not self.closed:
                self.running=False;self.db.close();self.closed=True
