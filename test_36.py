import os,unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
import livechart,strategies as st,pulse,shortcut
from test_stream import msg,series
from test_pulse import rows
class Signals(unittest.TestCase):
    def test_presets(self):
        for d in (1,-1):
            a=rows(d)
            for rule in st.PRESETS[:2]:
                self.assertEqual(pulse.metrics(a,a,a,rule,d,7*d)['side'],d)
            rule=st.PRESETS[1]
            for rank,pct in [(0,0),(21*d,8*d),(d,4*d),(-d,-8*d)]:
                self.assertEqual(pulse.metrics(a,a,a,rule,rank,pct)['side'],0)
            self.assertEqual(pulse.metrics(a,a,a,st.Rule(direction=-d))['side'],0)
    def test_pullback(self):
        for d in (1,-1):
            a=rows(d)
            a[-2][4]=a[-1][4]-d*.5
            self.assertEqual(pulse.metrics(a,rows(d),rows(d),st.PRESETS[2],d,d*4)['side'],d)
    def test_reversal(self):
        for d in (1,-1):
            a=rows(-d)
            a[-1][4]+=d*.7
            self.assertEqual(pulse.metrics(a,rows(d),rows(-d),st.PRESETS[3],-d,-d*8)['side'],d)
            self.assertEqual(pulse.metrics(a,rows(d),rows(-d),st.PRESETS[3],d,d*8)['side'],0)
    def test_invalid(self):
        for kw in [dict(volume=float('nan')),dict(style=4),dict(top=-1),dict(lookback=0),dict(extreme=80)]:
            with self.assertRaises(ValueError):st.Rule(**kw)
    def test_board(self):
        raw=[dict(symbol=k,priceChangePercent=v,closeTime=1000) for k,v in zip('ABCDE',[8,-7,15,-9,90])]
        self.assertEqual(st.board(raw,set('ABCD'),1100),dict(A=(2,8),B=(-2,-7),C=(1,15),D=(-1,-9)))
        self.assertFalse(st.board(raw,set('ABCD'),150000))
        self.assertFalse(st.board(raw[:1],set('ABCD'),1100))
    def test_urls(self):
        with patch('urllib.request.urlopen') as req,patch('json.load',return_value=[]):
            for part in ['ticker/bookTicker','positionSide/dual','v1/ticker/24hr','v3/balance']:
                pulse.API('paper').call(part)
                self.assertEqual(req.call_args.args[0].full_url.split('?')[0],'https://fapi.binance.com/fapi/'+(part if part.startswith('v') else 'v1/'+part))
class Chart(unittest.TestCase):
    def test_open_candle(self):
        key=('ABCUSDT','UM','1m',False)
        raw=dict(msg(1200,x=False),E=72000100)
        row,ts,closed=livechart.bar(raw,key)
        self.assertFalse(closed)
        self.assertIsNone(livechart.bar(raw,('OTHER','UM','1m',False)))
        candles=series(1,1200)
        self.assertTrue(livechart.merge(candles,row))
        self.assertTrue(livechart.merge(candles,livechart.bar(dict(msg(1200,c=12,v=10),E=72000200),key)[0]))
        self.assertEqual(candles[-1][4],12)
        self.assertTrue(livechart.merge(candles,row))
        self.assertEqual(candles[-1][4],12)
        self.assertFalse(livechart.merge(candles,series(1,1203)[-1]))
    @unittest.skipUnless(os.name=='nt','Windows COM')
    def test_desktop(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            home=Path(__file__).resolve().parent
            for _ in range(2):shortcut.create(home,home/'JX.ico',dest)
            self.assertEqual(len(list(dest.glob('*.lnk'))),1)
