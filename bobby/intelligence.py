"""Causal, research-only intelligence. No execution dependencies."""
from dataclasses import dataclass
from collections import deque
from bisect import bisect_left
from math import sqrt, isfinite
from statistics import mean, pstdev
from .marketdata import Validator

NS = 1_000_000_000
HORIZONS = (5, 15, 30, 60)
FEATURE_VERSION = "m3-v1"
FEATURES = ("imbalance", "momentum", "reversion", "cross", "volatility", "spread")


@dataclass(frozen=True)
class Feature:
    contract: str
    timestamp: int
    source: str
    kind: str
    bid: int
    ask: int
    values: tuple


class FeatureEngine:
    """Receive-time causal history, scoped to a single provider and provenance."""
    def __init__(self, window_seconds=60):
        if window_seconds < 5:
            raise ValueError("window must be at least five seconds")
        self.window = window_seconds*NS
        self.validator = Validator()
        self.history = {}
        self.provenance = None

    def push(self, q):
        provenance = (q.source, q.kind)
        if self.provenance is not None and provenance != self.provenance:
            raise ValueError("mixed source or provenance")
        self.provenance = provenance
        if not self.validator.accept(q):
            return None
        now = q.recv_ns
        for history in self.history.values():
            while history and history[0][0] < now-self.window:
                history.popleft()
        h = self.history.setdefault(q.contract, deque())
        mid = (q.bid_ticks+q.ask_ticks)/2
        h.append((now, mid))
        if len(h) < 2 or now-h[0][0] < 5*NS:
            return None
        mids = [m for _,m in h]
        momentum = (mid/mids[0]-1)*10000
        vol = pstdev([(b/a-1)*10000 for a,b in zip(mids,mids[1:])])
        sd = pstdev(mids)
        reversal = (mean(mids)-mid)/sd if sd else 0.0
        # Pair only identical expiry suffix and sufficiently fresh other index.
        peer = ("MNQ" if q.contract.startswith("MES") else "MES")+q.contract[3:]
        other = self.history.get(peer)
        if (not other or now-other[-1][0] > 2*NS or len(other)<2 or
                now-other[0][0]<5*NS):
            return None
        cross = (other[-1][1]/other[0][1]-1)*10000-momentum
        values = ((q.bid_size-q.ask_size)/(q.bid_size+q.ask_size),
                  momentum, reversal, cross, vol, float(q.ask_ticks-q.bid_ticks))
        return Feature(q.contract, now, q.source, q.kind, q.bid_ticks, q.ask_ticks, values)


@dataclass(frozen=True)
class Label:
    feature: Feature
    end: int
    horizon: int
    long_ticks: float
    short_ticks: float


def labels(features, horizon, tolerance_ns=2*NS):
    """First available quote at/after horizon; executable bid/ask gross labels.
    No labels across contract/source/kind; no future prices in features.
    """
    if horizon not in HORIZONS or tolerance_ns < 0:
        raise ValueError("invalid label horizon")
    groups = {}
    for f in features:
        groups.setdefault((f.contract,f.source,f.kind), []).append(f)
    output = []
    for group in groups.values():
        group.sort(key=lambda f:f.timestamp)
        times = [f.timestamp for f in group]
        for f in group:
            target = f.timestamp+horizon*NS
            j = bisect_left(times,target)
            if j<len(group) and times[j]-target<=tolerance_ns:
                future=group[j]
                output.append(Label(f,future.timestamp,horizon,
                    future.bid-f.ask,f.bid-future.ask))
    return sorted(output,key=lambda row:row.feature.timestamp)


def split(rows, cutoff, embargo_ns=60*NS):
    """Purged chronological split, with embargo after cutoff."""
    if embargo_ns < 0:
        raise ValueError("negative embargo")
    return ([r for r in rows if r.end < cutoff],
            [r for r in rows if r.feature.timestamp >= cutoff+embargo_ns])


@dataclass(frozen=True)
class Baseline:
    """Conditional empirical means by sign of one feature, with shrinkage."""
    index: int
    horizon: int
    means: tuple
    counts: tuple
    probabilities: tuple

    def predict(self, feature):
        v=feature.values[self.index]
        bucket=0 if v<0 else 1 if v==0 else 2
        a,b=self.means[bucket]
        return {"long_ticks":a,"short_ticks":b,"observations":self.counts[bucket],
                "long_positive_probability":self.probabilities[bucket][0],
                "short_positive_probability":self.probabilities[bucket][1]}


def train(rows,index,horizon,shrinkage=10):
    if not 0<=index<len(FEATURES) or horizon not in HORIZONS or shrinkage<=0:
        raise ValueError("invalid baseline configuration")
    if not rows or any(r.horizon!=horizon for r in rows):
        raise ValueError("empty or mismatched training labels")
    if len({(r.feature.source,r.feature.kind,r.feature.contract) for r in rows})!=1:
        raise ValueError("train separately by contract/source/provenance")
    buckets=[[],[],[]]
    for r in rows:
        v=r.feature.values[index]
        buckets[0 if v<0 else 1 if v==0 else 2].append(r)
    prior=(mean(r.long_ticks for r in rows),mean(r.short_ticks for r in rows))
    probs=(mean(r.long_ticks>0 for r in rows),mean(r.short_ticks>0 for r in rows))
    means=tuple(tuple((sum(getattr(r,k) for r in b)+shrinkage*p)/(len(b)+shrinkage)
        for k,p in zip(("long_ticks","short_ticks"),prior)) for b in buckets)
    probabilities=tuple(tuple((sum(getattr(r,k)>0 for r in b)+shrinkage*p)/(len(b)+shrinkage)
        for k,p in zip(("long_ticks","short_ticks"),probs)) for b in buckets)
    return Baseline(index,horizon,means,tuple(map(len,buckets)),probabilities)


def evaluate(model,rows):
    if not rows or any(r.horizon!=model.horizon for r in rows):
        raise ValueError("empty or mismatched evaluation")
    errors=[]
    for r in rows:
        p=model.predict(r.feature)
        errors.extend(((p["long_ticks"]-r.long_ticks)**2,
                       (p["short_ticks"]-r.short_ticks)**2))
    return {"samples":len(rows),"rmse_ticks":sqrt(mean(errors))}


def agents(f, models=(), fee_usd=0.5, slip_ticks=1):
    """Seven specialist analytical modules. No trading signals or orders."""
    if not isfinite(fee_usd) or fee_usd<0 or slip_ticks<0:
        raise ValueError("invalid cost assumptions")
    names=("order_flow","micro_momentum","mean_reversion","cross_market")
    results=[]
    for i,name in enumerate(names):
        predictions=[{"horizon":m.horizon,**m.predict(f)} for m in models if m.index==i]
        results.append({"agent":name,"feature":f.values[i],"predictions":predictions})
    vol=f.values[4]
    results.append({"agent":"market_regime","label":"high_volatility" if vol>1 else "low_volatility",
                    "volatility_bps":vol,"threshold_is_provisional":True})
    tick=1.25 if f.contract.startswith("MES") else 0.5
    results.append({"agent":"execution_cost","spread_ticks":f.ask-f.bid,
                    "extra_cost_ticks":2*slip_ticks+2*fee_usd/tick,
                    "assumed":True})
    results.append({"agent":"learning_research","mode":"offline_only",
                    "model_count":len(models),"promotion":"disabled"})
    return results
