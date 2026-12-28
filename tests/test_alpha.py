import unittest
import tempfile
import csv
import random
from pathlib import Path
from bobby.alpha import Bar,ns,read_bars,features,observations,partitions,competition,lead_lag

def bars(n=1000):
    rng=random.Random(17);p=20000;out=[]
    for i in range(n):
        p+=rng.choice((-0.25,0,.25))
        out.append(Bar(i,p,p+.25,rng.randint(1,10),rng.randint(1,10),rng.randint(-10,10)))
    return out

class AlphaTests(unittest.TestCase):
    def test_nanoseconds(self):
        self.assertEqual(ns("1970-01-01T00:00:01.000000001Z"),1000000001)
    def test_csv_repeated_sequence(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"quotes.csv"
            keys="symbol ts_recv ts_event bid_px_00 ask_px_00 bid_sz_00 ask_sz_00 sequence".split()
            with p.open("w",newline="") as f:
                w=csv.writer(f);w.writerow(keys)
                w.writerows([["MNQH7",1000000001,1000000000,100,100.25,2,3,1],
                             ["MNQH7",1000000002,1000000000,100,100.25,5,3,1],
                             ["MNQH7",2000000001,2000000000,100,100.25,4,3,2]])
            b=list(read_bars(p,"MNQH7"));self.assertEqual(len(b),2)
            self.assertEqual((b[0].second,b[0].bsize,b[0].ofi),(2,5,3))
    def test_prefix_causality(self):
        a=bars();self.assertEqual(list(features(a[:100],a[:100])),list(features(a,a))[:95])
    def test_gap_rejected(self):
        a=bars(20);b=a[:10]+a[11:]
        self.assertFalse(any(x.second in range(10,16) for x in features(a,b)))
    def test_split_purge(self):
        obs=list(observations(list(features(bars())),15,4))
        a,b,c=partitions(obs)
        self.assertLess(max(x[1] for x in a)+60,b[0][0].second)
        self.assertLess(max(x[1] for x in b)+60,c[0][0].second)
    def test_competition(self):
        r=competition(list(features(bars(),bars())),paired=True)
        self.assertEqual(len(r["models"]),10)
        self.assertEqual(r["activation"],"disabled")
        self.assertTrue(all(0<=m["brier"]<=1 for m in r["models"]))
    def test_lead_lag(self):
        r=lead_lag(bars(),bars());self.assertEqual(len(r),5)
        self.assertTrue(all(-1<=x["correlation"]<=1 for x in r))
