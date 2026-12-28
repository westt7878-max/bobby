"""Nanosecond synthetic paper execution. No broker, network or live orders."""
from dataclasses import dataclass, asdict
from decimal import Decimal as D
from .marketdata import Validator
from .core import INSTRUMENTS

NS=10**9

@dataclass(frozen=True)
class Limits:
    capital: D
    loss: D
    drawdown: D
    max_qty: int=1
    latency_ns: int=50_000_000
    ttl_ns: int=2*NS
    stale_ns: int=2*NS
    hold_ns: int=60*NS
    fee_usd: D=D("0.50")
    fx: D=D("0.80")
    slip_ticks: int=1
    max_spread: int=4

    def __post_init__(self):
        if any(not x.is_finite() or x<=0 for x in (self.capital,self.loss,self.drawdown,self.fx)):
            raise ValueError("invalid limits")
        if not self.fee_usd.is_finite() or self.fee_usd<0:
            raise ValueError("invalid fee")
        if any(type(v) is not int or v<0 for v in (self.latency_ns,self.slip_ticks)):
            raise ValueError("invalid latency/slippage")
        if any(type(v) is not int or v<=0 for v in (self.max_qty,self.ttl_ns,self.stale_ns,self.hold_ns,self.max_spread)):
            raise ValueError("invalid integer limit")
        if self.hold_ns>60*NS or self.ttl_ns<=self.latency_ns:
            raise ValueError("invalid timing")

def opportunity(prediction, contract, limits, *, min_observations=30, buffer_ticks=D("1")):
    """Predicted bid/ask executable gross already includes spread. Deduct extra costs once."""
    tick=INSTRUMENTS[contract[:3]].tick_usd
    extra=2*limits.slip_ticks+2*limits.fee_usd/tick
    scores={s:D(str(prediction[k]))-extra-buffer_ticks for s,k in ((1,"long_ticks"),(-1,"short_ticks"))}
    if not all(v.is_finite() for v in scores.values()) or prediction["observations"]<min_observations:
        return 0, scores
    side=max(scores,key=scores.get)
    return (side if scores[side]>0 else 0),scores

@dataclass
class Order:
    id: int
    contract: str
    side: int
    qty: int
    remaining: int
    created: int
    eligible: int
    expires: int
    reduce_only: bool
    status: str="pending"

class PaperEngine:
    def __init__(self,limits):
        self.limits=limits
        self.cash=limits.capital
        self.peak=limits.capital
        self.now=0
        self.validator=Validator()
        self.quotes={}
        self.orders=[]
        self.journal=[]
        self.position=0
        self.contract=None
        self.avg=D(0)
        self.opened=None
        self.halted=False
        self.reason=None

    def log(self,event,**fields):
        self.journal.append(dict(index=len(self.journal),ns=self.now,event=event,**fields))

    def tick_gbp(self,c):
        return INSTRUMENTS[c[:3]].tick_usd*self.limits.fx

    def fresh(self,c):
        return c in self.quotes and self.now-self.quotes[c].recv_ns<=self.limits.stale_ns

    def equity(self):
        if not self.position:
            return self.cash
        if not self.fresh(self.contract):
            return None
        q=self.quotes[self.contract]
        mark=q.bid_ticks-self.limits.slip_ticks if self.position>0 else q.ask_ticks+self.limits.slip_ticks
        return self.cash+(D(mark)-self.avg)*self.position*self.tick_gbp(self.contract)-abs(self.position)*self.limits.fee_usd*self.limits.fx

    def active(self):
        return [o for o in self.orders if o.status in ("pending","partial")]

    def submit(self,c,side,qty,reduce_only=False):
        reason=None
        if type(qty) is not int or qty<=0 or side not in (-1,1):
            reason="invalid order"
        elif not self.fresh(c):
            reason="missing or stale quote"
        elif self.active():
            reason="working order exists"
        elif reduce_only:
            if c!=self.contract or qty>abs(self.position) or self.position*side>=0:
                reason="invalid reduction"
        elif self.halted or self.position or qty>self.limits.max_qty:
            reason="halt or exposure limit"
        else:
            q=self.quotes[c]
            cost=(q.ask_ticks-q.bid_ticks+2*self.limits.slip_ticks)*self.tick_gbp(c)*qty+2*self.limits.fee_usd*self.limits.fx*qty
            if q.ask_ticks-q.bid_ticks>self.limits.max_spread:
                reason="spread limit"
            elif self.cash-cost<INSTRUMENTS[c[:3]].demo_margin_gbp*qty:
                reason="synthetic margin limit"
            elif self.limits.capital-self.cash+cost>=self.limits.loss or self.peak-self.cash+cost>=self.limits.drawdown:
                reason="risk headroom"
        if reason:
            self.log("reject",contract=c,reason=reason)
            return None
        o=Order(len(self.orders)+1,c,side,qty,qty,self.now,self.now+self.limits.latency_ns,self.now+self.limits.ttl_ns,reduce_only)
        self.orders.append(o);self.log("submit",order=o.id,qty=qty,reduce_only=reduce_only)
        return o

    def cancel(self,o,reason="cancelled"):
        if o in self.active():
            o.status="cancelled"
            self.log("cancel",order=o.id,reason=reason)

    def halt(self,reason="manual emergency stop"):
        if not self.halted:
            self.halted=True;self.reason=reason;self.log("halt",reason=reason)
        for o in self.active():
            if not o.reduce_only:
                self.cancel(o,"halt")
        self.request_flatten()

    def request_flatten(self):
        if self.position and not self.active() and self.fresh(self.contract):
            self.submit(self.contract,-1 if self.position>0 else 1,abs(self.position),True)

    def risk(self):
        eq=self.equity()
        if eq is None:
            self.halt("stale position quote")
            return
        self.peak=max(self.peak,eq)
        if self.limits.capital-eq>=self.limits.loss or self.peak-eq>=self.limits.drawdown:
            self.halt("loss or drawdown limit")
        if self.position and self.now-self.opened>=self.limits.hold_ns:
            self.halt("holding limit")

    def fill(self,o,q):
        if o.reduce_only and (self.contract!=o.contract or self.position*o.side>=0):
            self.cancel(o,"no reducible position");return
        if not o.reduce_only and (self.halted or q.ask_ticks-q.bid_ticks>self.limits.max_spread):
            self.cancel(o,"fill risk gate");return
        qty=min(o.remaining,q.ask_size if o.side>0 else q.bid_size)
        if o.reduce_only:
            qty=min(qty,abs(self.position))
        else:
            qty=min(qty,self.limits.max_qty-abs(self.position))
            # Recheck margin and loss headroom at actual fill quote.
            cost=(q.ask_ticks-q.bid_ticks+2*self.limits.slip_ticks)*self.tick_gbp(o.contract)*qty+2*self.limits.fee_usd*self.limits.fx*qty
            eq=self.equity()
            if eq is None or eq-cost<INSTRUMENTS[o.contract[:3]].demo_margin_gbp*(abs(self.position)+qty) or self.limits.capital-eq+cost>=self.limits.loss or self.peak-eq+cost>=self.limits.drawdown:
                self.cancel(o,"fill risk headroom");return
        if qty<=0:
            self.cancel(o,"no available risk capacity");return
        price=D(q.ask_ticks+self.limits.slip_ticks if o.side>0 else q.bid_ticks-self.limits.slip_ticks)
        fee=qty*self.limits.fee_usd*self.limits.fx
        pnl=D(0)
        if o.reduce_only:
            pnl=(price-self.avg)*qty*(1 if self.position>0 else -1)*self.tick_gbp(o.contract)
            self.position+=o.side*qty
            if not self.position:
                self.contract=None;self.avg=D(0);self.opened=None
        else:
            old=abs(self.position)
            self.avg=(self.avg*old+price*qty)/(old+qty)
            self.position+=o.side*qty;self.contract=o.contract
            if self.opened is None:self.opened=self.now
        self.cash+=pnl-fee
        o.remaining-=qty
        o.status="filled" if not o.remaining else "partial"
        self.log("fill",order=o.id,contract=o.contract,qty=qty,side=o.side,price_ticks=str(price),fee_gbp=str(fee),realized_gbp=str(pnl),cash_gbp=str(self.cash),status=o.status)

    def ingest(self,q):
        if q.kind!="synthetic":
            self.halt("unvalidated provenance");raise ValueError("M4 synthetic only")
        try:
            accepted=self.validator.accept(q)
        except ValueError:
            self.halt("invalid receive order");raise
        if not accepted:return
        self.now=q.recv_ns;self.quotes[q.contract]=q
        for o in self.active():
            if self.now>=o.expires:
                o.status="expired";self.log("expire",order=o.id)
        self.risk()
        # Require a subsequent event, never fill on the decision quote.
        for o in self.active():
            if o.contract==q.contract and self.now>=o.eligible and self.now>o.created:
                self.fill(o,q)
        self.risk()
        if self.halted:self.request_flatten()

    def snapshot(self):
        return dict(mode="SYNTHETIC PAPER ONLY",cash_gbp=self.cash,equity_gbp=self.equity(),
                    position=self.position,contract=self.contract,halted=self.halted,reason=self.reason,
                    flatten_pending=bool(self.halted and self.position),orders=[asdict(o) for o in self.orders],journal=list(self.journal))
