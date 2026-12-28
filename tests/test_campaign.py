import unittest
import tempfile
from decimal import Decimal as D
from pathlib import Path
from bobby.campaign import campaign

class CampaignTests(unittest.TestCase):
    def test_cumulative_and_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            a=campaign(root,D("10000"),D("200"),D("500"),3)
            self.assertEqual(len(a["sessions"]),3)
            for x,y in zip(a["sessions"],a["sessions"][1:]):
                self.assertEqual(x["closing_gbp"],y["opening_gbp"])
            self.assertEqual(a,campaign(root,D("10000"),D("200"),D("500"),3))
            print("CAMPAIGN VERIFIED",len(a["sessions"]),"reconciled sessions",flush=True)

    def test_uncommitted_session_blocks(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/"session-001.sqlite").touch()
            with self.assertRaises(RuntimeError):
                campaign(root,D("10000"),D("200"),D("500"),2)
            with self.assertRaises(RuntimeError):
                campaign(root,D("10000"),D("200"),D("500"),2)

    def test_configuration_validation(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                campaign(root,D("10000"),D("200"),D("500"),31)
