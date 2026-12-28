"""V1.1 offline alpha research. No order interface. CSV data stays private."""
import csv
import re
from datetime import datetime, timezone
from dataclasses import dataclass
from math import exp, sqrt, isfinite
from statistics import mean
from collections import deque
from bisect import bisect_left

NS=10**9
HORIZONS=(5,15,30,60)
NAMES=("imbalance","microprice_ticks","ofi","return_5s","volatility_5s","peer_return_5s","spread_ticks")
STAMP=re.compile(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?Z")

def ns(value):
    if value.isdigit():return int(value)
    m=STAMP.fullmatch(value)
    if not m:raise ValueError("UTC nanosecond timestamp required")
    base=datetime.fromisoformat(m[1]).replace(tzinfo=timezone.utc)
    return int(base.timestamp())*NS+int((m[2] or "").ljust(9,"0"))

@dataclass(frozen=True)
class Bar:
    second:int
    bid:float
    ask:float
    bsize:int
    asize:int
    ofi:float

def read_bars(path,contract):
    """Last quote received during each complete second; preserve repeated sequences.
    OFI sums best-level queue changes, not signed executed volume.
    """
    if not re.fullmatch(r"M(?:ES|NQ)[HMUZ]\d{1,4}",contract):raise ValueError("explicit contract required")
    last=-1; prev=None; bucket=None; total=0.; current=None
    with open(path,newline="") as f:
        for r in csv.DictReader(f):
            if r["symbol"]!=contract:continue
            t=ns(r["ts_recv"])
            if t<last or ns(r["ts_event"])>t:raise ValueError("timestamp order")
            last=t
            b,a=float(r["bid_px_00"]),float(r["ask_px_00"])
            bs,az=int(r["bid_sz_00"]),int(r["ask_sz_00"])
            if not all(isfinite(x) and x>0 and (x*4).is_integer() for x in (b,a)) or b>=a or min(bs,az)<=0:
                raise ValueError("invalid book")
            sec=t//NS
            if bucket is not None and sec!=bucket:
                yield current
                total=0.
                if sec!=bucket+1:prev=None
            if prev:
                pb,pa,pbs,paz=prev
                total+=(bs if b>=pb else 0)-(pbs if b<=pb else 0)-(az if a<=pa else 0)+(paz if a>=pa else 0)
            bucket=sec;prev=(b,a,bs,az)
            current=Bar(sec+1,b,a,bs,az,total)
    if current is not None:yield current

@dataclass(frozen=True)
class Row:
    second:int
    values:tuple
    bid:float
    ask:float

def features(primary,peer=None):
    """At integer boundary t only quotes received strictly before t are available.
    No carry across missing seconds; optional peer must be contemporaneous.
    """
    p={b.second:b for b in primary};q={b.second:b for b in peer} if peer is not None else None
    for t,b in sorted(p.items()):
        if any(t-i not in p for i in range(6)):continue
        if q is not None and any(t-i not in q for i in range(6)):continue
        mid=lambda x:(x.bid+x.ask)/2
        mids=[mid(p[t-i]) for i in range(5,-1,-1)]
        ret=(mids[-1]/mids[0]-1)*10000
        vol=sqrt(mean(((v/u-1)*10000)**2 for u,v in zip(mids,mids[1:])))
        peer_ret=(mid(q[t])/mid(q[t-5])-1)*10000 if q is not None else 0.
        imbalance=(b.bsize-b.asize)/(b.bsize+b.asize)
        micro=(b.ask*b.bsize+b.bid*b.asize)/(b.bsize+b.asize)
        yield Row(t,(imbalance,(micro-mid(b))*4,b.ofi,ret,vol,peer_ret,(b.ask-b.bid)*4),b.bid,b.ask)

def observations(rows,horizon,extra_ticks):
    if horizon not in HORIZONS or not isfinite(extra_ticks) or extra_ticks<0:raise ValueError("invalid research settings")
    by={r.second:r for r in rows}
    # One second entry delay; use observed ask/bid at that boundary as a proxy,
    # not a guaranteed executable fill. Require complete feature grid.
    for t,r in sorted(by.items()):
        if any(t+i not in by for i in range(1,horizon+2)):continue
        entry,exit=by[t+1],by[t+horizon+1]
        yield (r,t+horizon+1,(exit.bid-entry.ask)*4-extra_ticks,(entry.bid-exit.ask)*4-extra_ticks)

def partitions(obs):
    if len(obs)<300:raise ValueError("insufficient observations")
    a=obs[len(obs)//2][0].second;b=obs[3*len(obs)//4][0].second
    groups=([o for o in obs if o[1]<a-60],
            [o for o in obs if o[0].second>=a and o[1]<b-60],
            [o for o in obs if o[0].second>=b])
    if min(map(len,groups))<30:raise ValueError("insufficient purged partitions")
    return groups

def sigmoid(z):return 1/(1+exp(-max(-35,min(35,z))))

def fit(train,indices,side):
    """Regularized logistic classifier; scaling learned only from training."""
    xs=[o[0].values for o in train]; ys=[o[side]>0 for o in train]
    mu=[mean(x[i] for x in xs) for i in indices]
    sd=[sqrt(mean((x[i]-m)**2 for x in xs)) or 1 for i,m in zip(indices,mu)]
    def transform(x):return [1.]+[max(-8,min(8,(x[i]-m)/s)) for i,m,s in zip(indices,mu,sd)]
    vectors=[transform(x) for x in xs];w=[0.]*(len(indices)+1)
    for _ in range(100):
        errors=[sigmoid(sum(a*b for a,b in zip(w,x)))-y for x,y in zip(vectors,ys)]
        w=[v-.1*(mean(e*x[j] for e,x in zip(errors,vectors))+.01*v) for j,v in enumerate(w)]
    return lambda x:sigmoid(sum(a*b for a,b in zip(w,transform(x))))

def competition(rows,horizon=15,extra_ticks=4.,paired=False):
    """Fixed candidates; train, calibrate and evaluate independently.
    Calibration buckets estimate both probability and net return.
    No selection/promotion, no equity or trade claims from overlapping labels.
    """
    train,cal,test=partitions(list(observations(rows,horizon,extra_ticks)))
    models={"constant":(),"order_flow":(0,1,2),"momentum":(3,4,6),"combined":(0,1,2,3,4,6)}
    if paired:models["cross_market"]=(0,1,2,3,4,5,6)
    output=[]
    for name,idx in models.items():
        for side in (2,3):
            predict=fit(train,idx,side)
            buckets=[[] for _ in range(5)]
            for o in cal:buckets[min(4,int(predict(o[0].values)*5))].append(o[side])
            scores=[];candidate=[]
            for o in test:
                raw=predict(o[0].values);bucket=buckets[min(4,int(raw*5))]
                p=(sum(x>0 for x in bucket)+1)/(len(bucket)+2)
                scores.append((p-(o[side]>0))**2)
                if len(bucket)>=30 and mean(bucket)>0:candidate.append(o[side])
            output.append({"model":name,"side":"long" if side==2 else "short","brier":mean(scores),
                           "test_observations":len(test),"candidate_observations":len(candidate),
                           "candidate_mean_net_ticks":mean(candidate) if candidate else None})
    return {"horizon":horizon,"extra_cost_ticks":extra_ticks,"train":len(train),"calibration":len(cal),"test":len(test),
            "models":output,"paired":paired,"activation":"disabled",
            "warning":"Overlapping quote-label observations, not trades. Single window exploratory only; no financial validation."}

def lead_lag(primary,peer,lags=(1,5,15,30,60)):
    """Descriptive Pearson correlation of peer past return vs primary future return."""
    a={x.second:(x.bid+x.ask)/2 for x in primary};b={x.second:(x.bid+x.ask)/2 for x in peer}
    out=[]
    for lag in lags:
        if lag<=0:raise ValueError("positive lag required")
        xy=[(b[t]/b[t-lag]-1,a[t+lag]/a[t]-1) for t in sorted(a)
            if all(t+i in a for i in range(lag+1)) and all(t-i in b for i in range(lag+1))]
        if not xy:out.append({"lag":lag,"n":0,"correlation":None});continue
        x,y=zip(*xy);mx,my=mean(x),mean(y);dx=[v-mx for v in x];dy=[v-my for v in y]
        den=sqrt(sum(v*v for v in dx)*sum(v*v for v in dy))
        out.append({"lag":lag,"n":len(x),"correlation":sum(u*v for u,v in zip(dx,dy))/den if den else None})
    return out
