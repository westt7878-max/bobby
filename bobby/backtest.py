"""M5 synthetic research: chronological session splits and paper event replay.

No broker execution, no licensed data, no automatic model selection or promotion.
"""
from dataclasses import dataclass, asdict
from decimal import Decimal as D, ROUND_CEILING
from math import sqrt
from statistics import mean, stdev
import hashlib
import json
import random
from .marketdata import QuoteEvent
from .intelligence import FeatureEngine, labels, train, HORIZONS, NS
from .execution import PaperEngine, Limits, opportunity

STRATEGIES=("no_trade","random","momentum","mean_reversion",
            "order_flow_model","momentum_model","reversion_model","cross_model")
MODEL_INDEX=dict(zip(STRATEGIES[4:],range(4)))

@dataclass(frozen=True)
class Experiment:
    seed:int=31
    sessions:int=12
    seconds:int=240
    horizon:int=15
    capital:D=D("10000")
    loss:D=D("200")
    drawdown:D=D("500")
    bootstrap_draws:int=500

    def __post_init__(self):
        if type(self.seed) is not int or type(self.sessions) is not int or not 8<=self.sessions<=40:
            raise ValueError("require 8 to 40 sessions")
        if type(self.seconds) is not int or not 180<=self.seconds<=1800 or self.horizon not in HORIZONS:
            raise ValueError("invalid duration or horizon")
        if type(self.bootstrap_draws) is not int or not 100<=self.bootstrap_draws<=5000:
            raise ValueError("invalid bootstrap count")
        Limits(self.capital,self.loss,self.drawdown)

def fixture(cfg):
    """Separate synthetic sessions, with both instruments; no market inference."""
    rng=random.Random(cfg.seed)
    base=1767225600*NS
    sessions=[]
    for s in range(cfg.sessions):
        events=[]
        levels={"MESH6":24000,"MNQH6":80000}
        for t in range(cfg.seconds):
            common=rng.randint(-2,2)
            for i,c in enumerate(levels):
                levels[c]+=common+rng.randint(-2,2)
                now=base+s*86400*NS+t*NS+i
                events.append(QuoteEvent(c,now,now,t*2+i,levels[c],levels[c]+1,
                    rng.randint(1,8),rng.randint(1,8),"m5_fixture","synthetic"))
        sessions.append(events)
    return sessions

def session_features(events):
    engine=FeatureEngine()
    return [f for q in events if (f:=engine.push(q)) is not None]

def folds(n):
    """Expanding train; one validation session per fold; last two reserved."""
    if n<8:raise ValueError("insufficient sessions")
    return [(tuple(range(i)),(i,)) for i in range(3,n-2)],tuple(range(n-2,n))

def purged_training(rows, cutoff, embargo_ns=60*NS):
    if embargo_ns<0:raise ValueError("negative embargo")
    return [r for r in rows if r.end<cutoff-embargo_ns]

def choose(strategy,f,model,rng,limits):
    if strategy=="no_trade":return 0
    if strategy=="random":return rng.choice((-1,1))
    if strategy in ("momentum","mean_reversion"):
        v=f.values[1 if strategy=="momentum" else 2]
        return 1 if v>0 else -1 if v<0 else 0
    return opportunity(model.predict(f),f.contract,limits)[0]

def run_session(events,strategy,models,cfg,multiplier,seed):
    """Single position across both instruments; entries on a common decision grid.
    Subsequent quotes fill orders with M4 latency and risk controls.
    """
    if strategy not in STRATEGIES or multiplier not in (1,1.5,2):
        raise ValueError("unsupported scenario")
    mult=D(str(multiplier))
    # Integer tick slippage rounds up conservatively at 1.5x.
    limits=Limits(cfg.capital,cfg.loss,cfg.drawdown,fee_usd=D(".5")*mult,
                  slip_ticks=int(mult.to_integral_value(rounding=ROUND_CEILING)))
    e=PaperEngine(limits)
    fe=FeatureEngine();rng=random.Random(seed)
    start=events[0].recv_ns;end=events[-1].recv_ns
    curve=[(start,float(cfg.capital))]
    last_slot=-1;exit_due=None;decisions=0;abstains=0
    for q in events:
        e.ingest(q)
        f=fe.push(q)
        if e.position and exit_due is None:
            exit_due=e.opened+cfg.horizon*NS
        if not e.position and not e.active():exit_due=None
        if e.position and not e.active() and (e.now>=exit_due or e.now>=end-3*NS):
            e.submit(e.contract,-1 if e.position>0 else 1,abs(e.position),True)
        if e.now>=end-3*NS:
            for o in e.active():
                if not o.reduce_only:e.cancel(o,"session end")
            e.request_flatten()
        slot=(e.now-start)//((cfg.horizon+2)*NS)
        if (f is not None and f.contract.startswith("MES") and slot>last_slot
            and e.now+ (cfg.horizon+4)*NS <end and not e.position and not e.active() and not e.halted):
            last_slot=slot;decisions+=1
            side=choose(strategy,f,models.get(f.contract),rng,limits)
            if side:e.submit(f.contract,side,1)
            else:abstains+=1
        eq=e.equity()
        if eq is not None:curve.append((e.now,float(eq)))
    # Never count an unresolved position as realized profit.
    if e.position or e.active():raise ValueError("session not reconciled")
    fills=[j for j in e.journal if j["event"]=="fill"]
    trades=[];entry_fee=None
    for f in fills:
        fee=D(f["fee_gbp"])
        if entry_fee is None:entry_fee=fee
        else:
            trades.append(float(D(f["realized_gbp"])-fee-entry_fee));entry_fee=None
    if entry_fee is not None:raise ValueError("unpaired fills")
    pnl=float(e.cash-cfg.capital)
    if abs(sum(trades)-pnl)>1e-7:raise ValueError("ledger mismatch")
    peak=float(cfg.capital);dd=0.0
    for _,value in curve:
        peak=max(peak,value);dd=max(dd,(peak-value)/peak)
    return {"pnl":pnl,"gross_fill_pnl":sum(float(D(f["realized_gbp"])) for f in fills),
            "fees":sum(float(D(f["fee_gbp"])) for f in fills),"trades":trades,
            "drawdown":dd,"halted":e.halted,"decisions":decisions,"abstains":abstains,
            "equity_curve":curve,"slip_ticks":limits.slip_ticks}

def bootstrap_sessions(values,draws,seed):
    """Resample complete session P&Ls, not individual correlated trades."""
    if not values:raise ValueError("empty sessions")
    rng=random.Random(seed)
    dist=sorted(sum(rng.choice(values) for _ in values) for _ in range(draws))
    return {"draws":draws,"sessions":len(values),"p025":dist[int(.025*(draws-1))],
            "median":dist[(draws-1)//2],"p975":dist[int(.975*(draws-1))],
            "positive_fraction":sum(x>0 for x in dist)/draws}

def summarize(sessions,capital,draws,seed):
    p=[s["pnl"] for s in sessions]
    trades=[v for s in sessions for v in s["trades"]]
    gains=sum(v for v in trades if v>0);losses=-sum(v for v in trades if v<0)
    equity=[float(capital)];peak=equity[0];dd=0.0
    for s in sessions:
        base=equity[-1]
        for _,v in s["equity_curve"]:
            x=base+v-float(capital);peak=max(peak,x)
            if peak>0:dd=max(dd,(peak-x)/peak)
        equity.append(base+s["pnl"])
    sd=stdev(p) if len(p)>1 else 0
    return {"sessions":len(p),"net_gbp":sum(p),"gross_fill_gbp":sum(s["gross_fill_pnl"] for s in sessions),
            "fees_gbp":sum(s["fees"] for s in sessions),"trades":len(trades),
            "expectancy_gbp":mean(trades) if trades else None,
            "profit_factor":gains/losses if losses else None,
            "win_rate":sum(x>0 for x in trades)/len(trades) if trades else None,
            "session_sharpe_unannualized":mean(p)/sd if sd else None,
            "max_drawdown":dd,"session_equity":equity,"session_pnl":p,
            "halts":sum(s["halted"] for s in sessions),"decisions":sum(s["decisions"] for s in sessions),
            "abstains":sum(s["abstains"] for s in sessions),
            "bootstrap":bootstrap_sessions(p,draws,seed)}

def experiment(cfg=Experiment()):
    data=fixture(cfg)
    fs=[session_features(s) for s in data]
    rs=[labels(f,cfg.horizon) for f in fs]
    splits,holdout=folds(len(data))
    def fit(indices,cutoff):
        rows=purged_training([r for i in indices for r in rs[i]],cutoff)
        return {s:{c:train([r for r in rows if r.feature.contract==c],idx,cfg.horizon)
                   for c in ("MESH6","MNQH6")} for s,idx in MODEL_INDEX.items()}
    validation={};fold_reports=[]
    # Model choices fixed before evaluation. Holdout not used for fitting.
    for training,validation_idx in splits:
        i=validation_idx[0];cutoff=data[i][0].recv_ns
        fitted=fit(training,cutoff)
        fold_reports.append({"train":list(training),"validate":i,"cutoff_ns":cutoff})
        for s in STRATEGIES:
            for m in (1,1.5,2):
                validation.setdefault((s,m),[]).append(run_session(data[i],s,fitted.get(s,{}),cfg,m,cfg.seed+i))
    final_fit=fit(tuple(range(holdout[0])),data[holdout[0]][0].recv_ns)
    final={}
    for s in STRATEGIES:
        for m in (1,1.5,2):
            final[(s,m)]=[run_session(data[i],s,final_fit.get(s,{}),cfg,m,cfg.seed+i) for i in holdout]
    def report(results):
        return [dict(strategy=s,cost_multiplier=m,**summarize(v,cfg.capital,cfg.bootstrap_draws,cfg.seed))
                for (s,m),v in results.items()]
    config=asdict(cfg)
    ident=hashlib.sha256(json.dumps(config,sort_keys=True,default=str).encode()).hexdigest()
    return {"release":"0.5.0-alpha","mode":"SYNTHETIC RESEARCH ONLY","experiment_id":ident,
            "configuration":{k:str(v) if isinstance(v,D) else v for k,v in config.items()},
            "folds":fold_reports,"holdout_sessions":list(holdout),"validation":report(validation),
            "holdout":report(final),"attribution":"Standalone feature-agent strategy comparison; not causal marginal attribution.",
            "warning":"Synthetic MES execution only; MNQ used as peer and fitted but not executed. Fixed FX/margin. Holdout is a fixture, not evidence of edge. Session bootstrap is illustrative; no annualized Sharpe or model promotion.",
            "genuine_data":"blocked","execution":"research_only"}
