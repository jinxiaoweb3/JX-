import time, unittest
import pulse,candles
class Preview46(unittest.TestCase):
    def test_mode(self):
        st=dict(balance=-5,start=50,losses=12,cool=time.time()+100,pos=dict(symbol='A'))
        cfg=pulse.Settings(slots=1,daily=1)
        for mode in ['demo','paper']:
            self.assertTrue(pulse.ready(st,cfg,mode))
        self.assertFalse(pulse.ready(st,cfg,'live'))
    def test_chart_prices(self):
        p=dict(d=-1,entry=100,lev=2,breakEvenPrice=99.9,liquidationPrice=149,sl=102,tp=98)
        self.assertEqual([v for _,v,_ in candles.reference_lines(p)],[100,99.9,149,98,102])
