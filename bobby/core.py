"""Deterministic synthetic replay; no network or brokerage execution."""
from dataclasses import dataclass, asdict
from decimal import Decimal as D
import random


@dataclass(frozen=True)
class Instrument:
    tick_usd: D
    demo_margin_gbp: D


# Exchange tick economics; margin and fees below are synthetic assumptions.
INSTRUMENTS = {"MES": Instrument(D("1.25"), D("1500")),
               "MNQ": Instrument(D("0.50"), D("2000"))}


@dataclass(frozen=True)
class Config:
    capital: D
    daily_loss: D
    drawdown: D
    fx_gbp_per_usd: D = D("0.80")
    fee_usd: D = D("0.50")  # per side, per contract
    slip_ticks: int = 1
    max_hold: int = 60
    max_age: int = 2

    def __post_init__(self):
        if not all(x.is_finite() and x > 0 for x in
                   (self.capital, self.daily_loss, self.drawdown, self.fx_gbp_per_usd)):
            raise ValueError("positive finite capital, limits and FX required")
        if not self.fee_usd.is_finite() or self.fee_usd < 0 or self.slip_ticks < 0:
            raise ValueError("invalid costs")
        if not 1 <= self.max_hold <= 60 or self.max_age < 0:
            raise ValueError("invalid time limits")


@dataclass(frozen=True)
class Quote:
    t: int  # synthetic elapsed seconds, not an exchange timestamp
    symbol: str
    bid: int  # integer ticks
    ask: int


@dataclass(frozen=True)
class Position:
    symbol: str
    side: int
    t: int
    entry: int
    decision_mid2: int  # twice midpoint to avoid fractional ticks


class Engine:
    def __init__(self, cfg):
        self.cfg = cfg
        self.balance = cfg.capital
        self.peak = cfg.capital
        self.position = None
        self.quotes = {}
        self.last_t = -1
        self.trades = []
        self.audit = []
        self.halted = False
        self.reason = None
        self.curve = [(0, cfg.capital)]

    def _cost(self):
        return self.cfg.fee_usd * self.cfg.fx_gbp_per_usd

    def _fresh(self, symbol):
        q = self.quotes.get(symbol)
        return q is not None and self.last_t - q.t <= self.cfg.max_age

    def _exit_price(self, q, side):
        return q.bid - self.cfg.slip_ticks if side == 1 else q.ask + self.cfg.slip_ticks

    def equity(self):
        p = self.position
        if p is None:
            return self.balance
        if not self._fresh(p.symbol):
            return None
        q = self.quotes[p.symbol]
        return self.balance + D((self._exit_price(q, p.side)-p.entry)*p.side) * INSTRUMENTS[p.symbol].tick_usd * self.cfg.fx_gbp_per_usd - self._cost()

    def ingest(self, q):
        previous = self.quotes.get(q.symbol)
        if (q.symbol not in INSTRUMENTS or q.t < 0 or q.t < self.last_t
                or (previous is not None and q.t <= previous.t)
                or q.bid <= self.cfg.slip_ticks or q.ask < q.bid
                or not all(type(x) is int for x in (q.t, q.bid, q.ask))):
            self.halt("invalid or out-of-order quote", flatten=False)
            raise ValueError("invalid or out-of-order quote")
        self.last_t = q.t
        self.quotes[q.symbol] = q
        if self.position and not self._fresh(self.position.symbol):
            self.halt("stale position quote", flatten=False)
        if self.halted and self.position and self._fresh(self.position.symbol):
            self.close("halt recovery")
        elif self.position and q.symbol == self.position.symbol and q.t-self.position.t >= self.cfg.max_hold:
            self.close("max holding time")
        self.check_risk()

    def check_risk(self):
        equity = self.equity()
        if equity is None:
            return
        self.peak = max(self.peak, equity)
        self.curve.append((self.last_t, equity))
        if not self.halted and (self.cfg.capital-equity >= self.cfg.daily_loss or self.peak-equity >= self.cfg.drawdown):
            self.halt("loss or drawdown limit")

    def open(self, symbol, side):
        reason = None
        if symbol not in INSTRUMENTS or side not in (-1, 1):
            reason = "invalid order"
        elif self.halted or self.position is not None:
            reason = "halted or position limit"
        elif not self._fresh(symbol):
            reason = "stale or missing quote"
        else:
            q = self.quotes[symbol]
            immediate_cost = D(q.ask-q.bid+2*self.cfg.slip_ticks)*INSTRUMENTS[symbol].tick_usd*self.cfg.fx_gbp_per_usd+2*self._cost()
            if self.balance-immediate_cost < INSTRUMENTS[symbol].demo_margin_gbp:
                reason = "synthetic margin limit"
            elif self.cfg.capital-self.balance+immediate_cost >= self.cfg.daily_loss or self.peak-self.balance+immediate_cost >= self.cfg.drawdown:
                reason = "insufficient risk headroom"
        if reason:
            self.audit.append((self.last_t, "reject", symbol, reason))
            return False
        q = self.quotes[symbol]
        entry = q.ask+self.cfg.slip_ticks if side == 1 else q.bid-self.cfg.slip_ticks
        self.position = Position(symbol, side, self.last_t, entry, q.bid+q.ask)
        self.balance -= self._cost()
        self.audit.append((self.last_t, "open", symbol, side))
        self.check_risk()
        return True

    def close(self, reason="demo exit"):
        p = self.position
        if p is None or not self._fresh(p.symbol):
            return False
        q = self.quotes[p.symbol]
        exit_price = self._exit_price(q, p.side)
        tick_gbp = INSTRUMENTS[p.symbol].tick_usd*self.cfg.fx_gbp_per_usd
        gross = D((exit_price-p.entry)*p.side)*tick_gbp
        mid_gross = D((q.bid+q.ask-p.decision_mid2)*p.side)*tick_gbp/2
        fees = 2*self._cost()
        net = gross-fees
        self.balance += gross-self._cost()
        self.trades.append(dict(symbol=p.symbol, side=p.side, entry_t=p.t, exit_t=self.last_t,
            entry_ticks=p.entry, exit_ticks=exit_price, gross_fill_gbp=gross,
            spread_slippage_gbp=mid_gross-gross, fees_gbp=fees, net_gbp=net, reason=reason))
        self.position = None
        self.audit.append((self.last_t, "close", p.symbol, reason))
        self.check_risk()
        return True

    def halt(self, reason="manual kill switch", flatten=True):
        if not self.halted:
            self.halted = True
            self.reason = reason
            self.audit.append((self.last_t, "halt", reason))
        if flatten:
            self.close(reason)

    def snapshot(self):
        return dict(version="0.1.0-alpha", mode="SYNTHETIC PAPER REPLAY", config=asdict(self.cfg),
                    balance_gbp=self.balance, equity_gbp=self.equity(),
                    position=asdict(self.position) if self.position else None,
                    halted=self.halted, halt_reason=self.reason, trades=self.trades,
                    events=self.audit, equity_curve=self.curve, quotes={k:asdict(v) for k,v in self.quotes.items()})


def synthetic(seed=7, seconds=180):
    """Seeded two-instrument, one-second quotes; no real market data."""
    rng = random.Random(seed)
    levels = {"MES": 24000, "MNQ": 80000}
    for t in range(seconds):
        for symbol in levels:
            levels[symbol] += rng.randint(-3, 3)
            yield Quote(t, symbol, levels[symbol], levels[symbol]+1)


def replay(cfg, seed=7, seconds=180):
    """Mechanical entry/exit fixture to exercise execution, not an AI strategy."""
    if seconds < 1:
        raise ValueError("positive duration required")
    e = Engine(cfg)
    for q in synthetic(seed, seconds):
        e.ingest(q)
        if q.symbol != "MNQ" or e.halted:
            continue
        if e.position and q.t-e.position.t >= 5:
            e.close()
        if q.t % 10 == 0 and q.t+5 < seconds:
            e.open("MES" if q.t % 20 == 0 else "MNQ", 1 if q.t % 20 == 0 else -1)
    e.close("session end")
    return e
