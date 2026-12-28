"""V0.2 research-only normalized quote ingestion and immutable batch replay."""
import csv
import hashlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class QuoteEvent:
    contract: str
    event_ns: int
    recv_ns: int
    sequence: int
    bid_ticks: int
    ask_ticks: int
    bid_size: int
    ask_size: int
    source: str
    kind: str

    def __post_init__(self):
        if not re.fullmatch(r'M(?:ES|NQ)[HMUZ][0-9]{1,4}', self.contract):
            raise ValueError('explicit quarterly MES/MNQ contract required')
        if self.kind not in ('synthetic', 'historical', 'delayed', 'live'):
            raise ValueError('invalid provenance kind')
        if not re.fullmatch(r'[A-Za-z0-9_-]+', self.source):
            raise ValueError('invalid source')
        values = (self.event_ns, self.recv_ns, self.sequence, self.bid_ticks,
                  self.ask_ticks, self.bid_size, self.ask_size)
        if any(type(v) is not int for v in values):
            raise ValueError('integer event fields required')
        if not (0 < self.event_ns < 2**63 and 0 < self.recv_ns < 2**63):
            raise ValueError('invalid timestamp')
        if self.sequence < 0 or not 0 < self.bid_ticks <= self.ask_ticks < 2**31:
            raise ValueError('invalid sequence or price')
        if min(self.bid_size, self.ask_size) <= 0:
            raise ValueError('two-sided positive size required')


def ticks(value, fixed_nano=False):
    p = Decimal(str(value)) / (Decimal(10)**9 if fixed_nano else 1)
    n = p / Decimal('0.25')
    if not n.is_finite() or n != n.to_integral_value() or not 0 < n < 2**31:
        raise ValueError('invalid or off-tick price')
    return int(n)


def normalized_csv(file):
    """Canonical CSV adapter; integer nanoseconds and ticks, explicit provenance."""
    for row in csv.DictReader(file):
        yield QuoteEvent(row['contract'], *(int(row[k]) for k in (
            'event_ns', 'recv_ns', 'sequence', 'bid_ticks', 'ask_ticks',
            'bid_size', 'ask_size')), row['source'], row['kind'])


def databento_csv(file, contracts, *, fixed_nano=False, kind='historical'):
    """MBP-1 CSV with numeric ns timestamps, explicit publisher/instrument mapping.

    Export integer timestamps; select decimal prices or fixed-nano prices explicitly.
    Mapping must be scoped to export interval; no continuous symbols accepted.
    Incomplete/invalid BBO rows fail closed rather than inventing quotes.
    """
    for row in csv.DictReader(file):
        key = (int(row['publisher_id']), int(row['instrument_id']))
        yield QuoteEvent(contracts[key], int(row['ts_event']), int(row['ts_recv']),
            int(row['sequence']), ticks(row['bid_px_00'], fixed_nano),
            ticks(row['ask_px_00'], fixed_nano), int(row['bid_sz_00']),
            int(row['ask_sz_00']), 'databento', kind)


class Validator:
    """Receive-order validation. Venue sequence is diagnostic, not a unique ID."""
    def __init__(self, max_gap_ns=2_000_000_000):
        if max_gap_ns < 0:
            raise ValueError('negative gap limit')
        self.max_gap_ns = max_gap_ns
        self.last_recv = None
        self.last = {}
        self.seen_at_recv = set()
        self.count = self.duplicates = self.gaps = self.late = 0

    def accept(self, event):
        if self.last_recv is not None and event.recv_ns < self.last_recv:
            raise ValueError('out-of-order receive timestamp')
        if self.last_recv != event.recv_ns:
            self.seen_at_recv.clear()
        self.last_recv = event.recv_ns
        if event in self.seen_at_recv:
            self.duplicates += 1
            return False
        self.seen_at_recv.add(event)
        key = (event.source, event.kind, event.contract)
        old = self.last.get(key)
        if old is not None:
            self.gaps += int(event.recv_ns-old.recv_ns > self.max_gap_ns)
            self.late += int(event.event_ns < old.event_ns)
        self.last[key] = event
        self.count += 1
        return True

    def report(self):
        return dict(accepted=self.count, duplicates=self.duplicates,
                    quote_gaps=self.gaps, late_exchange_events=self.late)


def _line(event):
    return (json.dumps(asdict(event), sort_keys=True, separators=(',', ':'))+'\n').encode()


def store_batch(root, events):
    """One UTC receive-day/source/kind per batch. Atomic no-overwrite publication.

    Canonical JSONL is content-addressed; caller retains original vendor bytes.
    """
    validator = Validator()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    partition = None
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
            temporary = Path(f.name)
            for event in events:
                day = datetime.fromtimestamp(event.recv_ns//10**9, timezone.utc).date().isoformat()
                current = (event.source, event.kind, day)
                if partition is not None and current != partition:
                    raise ValueError('mixed partition; split by source, kind and UTC receive day')
                partition = current
                if validator.accept(event):
                    line = _line(event)
                    f.write(line)
                    digest.update(line)
            f.flush()
            os.fsync(f.fileno())
        if partition is None:
            raise ValueError('empty batch')
        directory = root.joinpath(*partition)
        directory.mkdir(parents=True, exist_ok=True)
        dest = directory / (digest.hexdigest()+'.jsonl')
        try:
            os.link(temporary, dest)
        except FileExistsError:
            if dest.read_bytes() != temporary.read_bytes():
                raise ValueError('existing batch content mismatch')
        return dest, validator.report()
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def replay_batch(path):
    """Verify whole batch before exposing events; deterministic research replay."""
    path = Path(path)
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != path.stem:
        raise ValueError('batch integrity failure')
    validator = Validator()
    events = []
    for line in raw.splitlines():
        event = QuoteEvent(**json.loads(line))
        if not validator.accept(event):
            raise ValueError('duplicate in stored batch')
        events.append(event)
    return iter(events)


@dataclass(frozen=True)
class FXPoint:
    available_ns: int
    gbp_per_usd: Decimal
    source: str

    def __post_init__(self):
        if (type(self.available_ns) is not int or self.available_ns <= 0 or
                not self.gbp_per_usd.is_finite() or self.gbp_per_usd <= 0 or not self.source):
            raise ValueError('invalid FX point')


def fx_asof(points, decision_ns, max_age_ns):
    """Causal lookup by availability, not later publication or revision."""
    if max_age_ns < 0:
        raise ValueError('invalid FX age')
    eligible = [p for p in points if p.available_ns <= decision_ns]
    if not eligible:
        raise ValueError('missing causal FX')
    latest = max(eligible, key=lambda p: p.available_ns)
    if decision_ns-latest.available_ns > max_age_ns:
        raise ValueError('stale FX')
    return latest
