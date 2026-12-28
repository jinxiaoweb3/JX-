import unittest
from unittest.mock import patch
from decimal import Decimal
import marketintel as mi

class Tiers45(unittest.TestCase):
    def test_partial_sync_does_not_renew_missing(self):
        class Once:
            stopped=False
            def is_set(self):return self.stopped
            def wait(self,n):self.stopped=True
        t=mi.Tiers()
        levels=[(0,10000,50,Decimal('.005'))]
        t.snapshot=(1000,{'ATUSDT':levels})
        with patch.object(mi,'download',return_value={'BTCUSDT':levels}),patch.object(mi.time,'time',return_value=1800):
            t.run(Once(),None)
            self.assertEqual(t.get('ATUSDT',0)[0],50)
            self.assertFalse(t.pending)
        with patch.object(mi.time,'time',return_value=1901):
            self.assertIsNone(t.get('ATUSDT',0))
            self.assertEqual(t.get('BTCUSDT',0)[0],50)
