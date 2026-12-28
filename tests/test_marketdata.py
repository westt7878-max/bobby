import io
import tempfile
import unittest
from decimal import Decimal
from dataclasses import replace
from bobby.marketdata import (QuoteEvent, Validator, ticks, normalized_csv,
    databento_csv, store_batch, replay_batch, FXPoint, fx_asof)


BASE = 1767225600000000000


def event(n=0, **kwargs):
    e = QuoteEvent('MESH6', BASE+n, BASE+n+10, n, 24000, 24001, 3, 4, 'fixture', 'synthetic')
    return replace(e, **kwargs)


class MarketDataTests(unittest.TestCase):
    def test_subsecond_and_shared_sequence(self):
        v = Validator()
        self.assertTrue(v.accept(event()))
        self.assertTrue(v.accept(event(1, sequence=0)))
        self.assertFalse(v.accept(event(1, sequence=0)))
        self.assertEqual(v.report()['duplicates'], 1)

    def test_receive_order(self):
        v = Validator()
        v.accept(event(2))
        with self.assertRaises(ValueError):
            v.accept(event(1))

    def test_gaps_and_late(self):
        v = Validator(max_gap_ns=5)
        v.accept(event())
        v.accept(event(6, event_ns=BASE-1))
        self.assertEqual(v.report(), dict(accepted=2, duplicates=0, quote_gaps=1, late_exchange_events=1))

    def test_invalid_quote(self):
        for kw in [dict(contract='MES.c.0'), dict(bid_size=0), dict(ask_ticks=1), dict(event_ns=0)]:
            with self.assertRaises(ValueError):
                event(**kw)

    def test_ticks(self):
        self.assertEqual(ticks('6000.25'), 24001)
        self.assertEqual(ticks('6000250000000', True), 24001)
        for value in ['6000.1', 'NaN', 'Infinity']:
            with self.assertRaises(ValueError):
                ticks(value)

    def test_normalized_adapter(self):
        f = io.StringIO('contract,event_ns,recv_ns,sequence,bid_ticks,ask_ticks,bid_size,ask_size,source,kind\n'
            f'MESH6,{BASE},{BASE+10},0,24000,24001,3,4,fixture,synthetic\n')
        self.assertEqual(list(normalized_csv(f)), [event()])

    def test_databento_adapter(self):
        raw = ('publisher_id,instrument_id,ts_event,ts_recv,sequence,bid_px_00,ask_px_00,bid_sz_00,ask_sz_00\n'
               f'1,42,{BASE},{BASE+10},0,6000,6000.25,3,4\n')
        result = list(databento_csv(io.StringIO(raw), {(1,42): 'MESH6'}, kind='synthetic'))
        self.assertEqual(result, [event(source='databento')])
        with self.assertRaises(KeyError):
            list(databento_csv(io.StringIO(raw), {}, kind='synthetic'))

    def test_storage_and_integrity(self):
        with tempfile.TemporaryDirectory() as root:
            values = [event(), event(), event(1)]
            p, report = store_batch(root, values)
            self.assertEqual(report['duplicates'], 1)
            self.assertEqual(list(replay_batch(p)), [event(), event(1)])
            self.assertEqual(store_batch(root, values)[0], p)
            p.write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                replay_batch(p)
            with self.assertRaises(ValueError):
                store_batch(root, values)

    def test_mixed_partition(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                store_batch(root, [event(), event(1, kind='historical')])

    def test_fx_no_lookahead(self):
        a = FXPoint(BASE, Decimal('0.8'), 'fixture')
        b = FXPoint(BASE+10, Decimal('0.9'), 'fixture')
        self.assertEqual(fx_asof([b,a], BASE+5, 5), a)
        for now, age in [(BASE-1, 5), (BASE+20, 5)]:
            with self.assertRaises(ValueError):
                fx_asof([a,b], now, age)

    def test_10000_quotes(self):
        with tempfile.TemporaryDirectory() as root:
            p, report = store_batch(root, (event(n) for n in range(10000)))
            self.assertEqual(report['accepted'], 10000)
            self.assertEqual(sum(1 for _ in replay_batch(p)), 10000)


if __name__ == '__main__':
    unittest.main()
