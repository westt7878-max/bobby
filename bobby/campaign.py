"""Bounded multi-session synthetic campaign; cumulative capital, no live routing."""
from decimal import Decimal as D
from pathlib import Path
import json
import sqlite3
from contextlib import closing
from .operations import Operations, MAX_STEPS
from .release import Guard

def campaign(root, capital, loss, drawdown, sessions=5):
    if type(sessions) is not int or not 1<=sessions<=30:
        raise ValueError("sessions must be 1..30")
    if any(not v.is_finite() or v<=0 for v in (capital,loss,drawdown)):
        raise ValueError("invalid limits")
    root=Path(root);root.mkdir(mode=0o700,parents=True,exist_ok=True)
    guard=Guard(root/"campaign")
    clean=False
    try:
        if guard.unclean:raise RuntimeError("unclean campaign; operator reconciliation required")
        with closing(sqlite3.connect(root/"campaign.sqlite")) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS sessions (id INTEGER PRIMARY KEY, report TEXT)")
            cfg=json.dumps([str(capital),str(loss),str(drawdown),sessions])
            row=db.execute("SELECT value FROM config WHERE id=1").fetchone()
            if row and row[0]!=cfg:raise ValueError("campaign configuration mismatch")
            if not row:
                with db:db.execute("INSERT INTO config VALUES(1,?)",(cfg,))
            cash=capital;peak=capital;reports=[]
            saved=dict(db.execute("SELECT id,report FROM sessions"))
            if sorted(saved)!=list(range(1,len(saved)+1)) or len(saved)>sessions:
                raise ValueError("invalid session sequence")
            for i in range(1,sessions+1):
                headroom=drawdown-(peak-cash)
                if cash<=0 or headroom<=0:break
                path=root/f"session-{i:03}.sqlite"
                if i not in saved and path.exists():
                    raise RuntimeError("uncommitted session exists; reconcile manually")
                a=Operations(cash,min(loss,headroom),min(drawdown,headroom),path)
                try:
                    if i not in saved:
                        while a.snapshot()["step"]<MAX_STEPS:a.advance(100)
                    r=a.report()
                    if not r["complete"] or not r["reconciled"] or a.fault:
                        raise RuntimeError("session incomplete")
                    end=D(r["cash_gbp"])
                    peak=max(peak,a.session.engine.peak,end)
                    report={"session":i,"opening_gbp":str(cash),"closing_gbp":str(end),
                            "peak_gbp":str(peak),"fills":r["fills"],"reason":r["reason"],
                            "reconciled":True,"mode":"synthetic"}
                    encoded=json.dumps(report,sort_keys=True)
                    if i in saved:
                        if saved[i]!=encoded:raise RuntimeError("campaign reconciliation mismatch")
                    else:
                        with db:db.execute("INSERT INTO sessions VALUES(?,?)",(i,encoded))
                    reports.append(report);cash=end
                    # Only normal completion allows another session.
                    if r["reason"]!="session complete":break
                finally:a.close()
            clean=True
            return {"mode":"SYNTHETIC ONLY","sessions":reports,"cash_gbp":str(cash),
                    "requested":sessions,"financial_validation":"unvalidated"}
    finally:guard.close(clean=clean)
