"""Private offline research entrypoint; explicit licence acknowledgement required."""
import argparse,json
from pathlib import Path
from .alpha import read_bars,features,competition,lead_lag,HORIZONS

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--mnq",required=True);p.add_argument("--mes")
    p.add_argument("--ack-license",action="store_true",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    if not a.ack_license:p.error("confirm permitted local research use")
    out=Path(a.output)
    if out.exists():p.error("refuse overwrite")
    mnq=list(read_bars(a.mnq,"MNQH7"))
    mes=list(read_bars(a.mes,"MESH7")) if a.mes else None
    if not mnq or (a.mes and not mes):p.error("missing primary contract")
    rows=list(features(mnq,mes))
    report={"mode":"HISTORICAL EXPLORATORY ONLY","activation":"disabled",
            "paired":mes is not None,"feature_rows":len(rows),
            "lead_lag":lead_lag(mnq,mes) if mes is not None else [],
            "experiments":[competition(rows,h,c,mes is not None) for h in HORIZONS for c in (4.,6.,8.)],
            "warning":"Single-window quote proxies, not trades or independent financial evidence. Keep report private."}
    import os
    fd=os.open(out,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f:json.dump(report,f,indent=2,allow_nan=False)

if __name__=="__main__":main()
