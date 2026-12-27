import threading,unittest
from unittest.mock import patch
from streamfeed import Feed
import pulse,candles
meta=dict(contractType='PERPETUAL',marginAsset='USDT',quoteAsset='USDT')

def msg(idx,**kw):
    k=dict(t=idx*60000,T=(idx+1)*60000-1,s='ABCUSDT',i='1m',x=True,o='10',h='12',l='9',c='11',v='5')
    return dict(e='kline',s='ABCUSDT',k={**k,**kw})

def series(n,end):
    return [[i*n*60000,10,12,9,11,5*n,(i+1)*n*60000-1] for i in range(end//n-79,end//n)]

class Streams(unittest.TestCase):
    def setUp(self):
        self.s='ABCUSDT'
        self.feed=Feed(threading.Event())
        self.old=series(1,1200)
    def push(self,idx,**kw):
        self.feed.accept(msg(idx,**kw),{self.s})
    def test_closed_only(self):
        for invalid in (dict(x=False),dict(i='5m'),dict(T=2),dict(c='nan'),dict(l=-1),dict(s='OTHER')):
            self.push(1200,**invalid)
        self.assertFalse(self.feed.bars)
    def test_dedupe_and_gap(self):
        self.push(1201)
        self.assertIsNone(self.feed.roll(self.s,self.old,1202*60000))
        self.push(1200)
        self.push(1200)
        self.assertEqual(self.feed.roll(self.s,self.old,1202*60000),series(1,1202))
        self.assertEqual(self.feed.roll(self.s,self.old,1201*60000),series(1,1201))
    def test_boundary(self):
        scanner=pulse.Scanner(None)
        scanner.feed=self.feed
        key=('UM',self.s)
        scanner.cache[key]=[series(n,1199) for n in (5,15)]
        scanner.short[key]=series(1,1199)
        self.push(1199)
        with patch.object(scanner,'fetch') as fetch:
            r=scanner.inspect(('UM',self.s,meta,1200*60000))
            fetch.assert_not_called()
        self.assertEqual(r['source'],'WS')
        self.assertEqual(scanner.cache[key],[series(n,1200) for n in (5,15)])
        self.assertEqual(r['score'],pulse.metrics(*[series(n,1200) for n in (1,5,15)])['score'])
        with patch.object(scanner,'fetch',return_value=series(1,1201)) as fetch:
            r=scanner.inspect(('UM',self.s,meta,1201*60000))
            fetch.assert_called_once_with('UM',self.s,1,1201*60000)
            self.assertEqual(r['source'],'REST')
    def test_chart_unsigned(self):
        with patch.object(pulse.API,'call',return_value=self.old) as f:
            a=candles.load_chart((self.s,'UM','1m',False))
            f.assert_called_once_with('klines',coin=False,symbol=self.s,interval='1m',limit=99)
            self.assertEqual(candles.average(a,9)[-1],pulse.ema([v[4] for v in a],9))
