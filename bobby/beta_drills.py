"""M8 representative synthetic operational drills; no provider or broker connection."""
import json
import tempfile
from pathlib import Path
from decimal import Decimal as D
from .operations import Operations, MAX_STEPS
from .release import backup
from .marketdata import QuoteEvent, normalized_csv, store_batch, replay_batch

SCENARIOS=("normal","restart","manual_halt","watchdog","backup_restore")

def run_drills():
    results=[]
    for name in SCENARIOS:
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"session.sqlite"
            now=[0]
            def open_ops(p):
                return Operations(D("10000"),D("200"),D("500"),p,clock=lambda:now[0])
            a=open_ops(path)
            try:
                a.advance(21)
                if name=="restart":
                    before=a.snapshot();a.close();a=open_ops(path)
                    if a.snapshot()!=before:raise RuntimeError("restart mismatch")
                elif name=="manual_halt":
                    a.stop()
                elif name=="watchdog":
                    a.start();now[0]=4;a.tick()
                elif name=="backup_restore":
                    before=a.snapshot();a.close()
                    target=Path(root)/"restored.sqlite";backup(path,target)
                    a=open_ops(target)
                    if a.snapshot()!=before:raise RuntimeError("restore mismatch")
                for _ in range(10):
                    if a.snapshot()["step"]==MAX_STEPS:break
                    a.advance(100)
                s=a.snapshot();r=s["report"]
                if not r["complete"] or not r["reconciled"] or r["position"] or s["fault"]:
                    raise RuntimeError("unreconciled drill "+name)
                if name in ("manual_halt","watchdog") and not s["halted"]:
                    raise RuntimeError("halt lost")
                results.append({"scenario":name,"status":"pass","steps":s["step"],
                    "fills":r["fills"],"flat":True,"reconciled":True,"halt_reason":r["reason"],
                    "mode":"synthetic engineering drill"})
            finally:a.close()
    return {"release":"1.0.0b1","mode":"SYNTHETIC ONLY","sessions":results,
            "genuine_live_sessions":0,"financial_validation":"not established"}

def main():
    print(json.dumps(run_drills(),indent=2))

if __name__=="__main__":main()
