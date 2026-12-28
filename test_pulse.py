import unittest
from unittest.mock import patch
from pulse import signal,plan,risk,settle,paper_result,enter,Halt,Reject,universe

def rows(d):
    a=[[i,100,100+i*d*.05+.02,100+i*d*.05-.02,100+i*d*.05,20,i] for i in range(79)]
    a[-1][5]=45
    return a

meta=dict(symbol='ABCUSDT',baseAsset='ABC',status='TRADING',quoteAsset='USDT',underlyingType='COIN',
          contractType='PERPETUAL',filters=[dict(filterType=k,minQty='1',maxQty='1000000',stepSize='1')
          for k in ('LOT_SIZE','MARKET_LOT_SIZE')]+[dict(filterType='MIN_NOTIONAL',notional='5'),
          dict(filterType='PRICE_FILTER',tickSize='0.000001')])
class Mock:
    def __init__(self,fail=False):
        self.orders=[]
        self.fail=fail
    def mark(self,s): return .01
    def auth(self,path,method='GET',**kw):
        if path=='order':
            self.orders.append(kw)
            return dict(status='FILLED',executedQty=kw['quantity'],avgPrice='0.01')
        if path=='leverage': return dict(leverage=3)
        if path=='algoOrder':
            if self.fail: raise Reject(-1)
            self.orders.append(kw)
        if path=='openAlgoOrders': return self.orders[1:]
    def positions(self): return [dict(positionAmt='100',symbol='ABCUSDT',positionSide='LONG')]

class Test(unittest.TestCase):
    def test_trends(self):
        for d in (1,-1):
            a=rows(d)
            self.assertEqual(signal(a,a,a)[0],d)
            self.assertIsNone(signal(a,rows(-d),a))
            a[-1][5]=1
            self.assertIsNone(signal(a,a,a))
    def test_budget(self):
        st=dict(balance=50,start=50,losses=0)
        self.assertEqual(risk(st),.25)
        for b in [49.9,49.8,49.7]: settle(st,b)
        self.assertGreater(risk(st),0)
        for i in range(1,8):settle(st,49.7-i*.01)
        self.assertGreater(risk(st,mode="paper"),0)
        self.assertGreater(risk(st,mode="demo"),0)
        self.assertEqual(risk(st),0)
        st.update(balance=49,losses=0)
        self.assertEqual(risk(st),0)
        self.assertIsNone(plan(meta,.01,1,.02,.05))
    def test_brackets(self):
        for d in (1,-1):
            p=plan(meta,.01,d,.01,.25)
            self.assertLess(paper_result(p,float(p['sl'])),0)
            self.assertGreater(paper_result(p,float(p['tp'])),0)
            self.assertIsNone(paper_result(p,.01))
            api=Mock()
            enter(api,p)
            self.assertEqual(p['phase'],'protected')
            self.assertEqual(len(api.orders),3)
            for x in api.orders[1:]:
                self.assertEqual(x['closePosition'],'true')
                self.assertNotEqual(x['side'],api.orders[0]['side'])
    @patch('pulse.time.sleep')
    def test_reject(self,_):
        api=Mock(True)
        with self.assertRaises(Halt): enter(api,plan(meta,.01,1,.01,.25))
        self.assertEqual(api.orders[-1]['side'],'SELL')
        self.assertEqual(api.orders[-1]['quantity'],'100')
    def test_full_pass(self):
        import pulse,json,csv,tempfile
        from pathlib import Path
        class Fixture:
            mode='paper'
            def now(self): return 90000000
            def call(self,path,coin=False):
                file='coin.json' if coin else 'market.json'
                data=json.loads((Path(__file__).parent/file).read_text(encoding='utf8'))
                return dict(symbols=[dict(symbol=s,contractType=t,quoteAsset=q,marginAsset=m,status='TRADING') for s,t,q,m in data])
        a=pulse.Scanner(Fixture())
        def synthetic(g,s,n,end):
            if s=='BTCUSDT': raise ValueError('history')
            b=rows(1)
            if s=='DOGEUSDT': b[-1][5]=100
            return b
        a.fetch=synthetic
        with tempfile.TemporaryDirectory() as tmp,patch('pulse.ROOT',Path(tmp)):
            a.cycle(90000000)
            with (Path(tmp)/'paper_scan.csv').open(encoding='utf-8-sig') as h: data=list(csv.DictReader(h))
        self.assertEqual(len(set((r['market'],r['symbol']) for r in data)),868)
        self.assertEqual(sum(r['status']=='ok' for r in data),867)
        self.assertEqual(len(a.result[1]),775)
        self.assertEqual(a.result[1][0][0]['symbol'],'DOGEUSDT')
        self.assertIsNone(pulse.choose(Fixture(),.25,(0,a.result[1])))
    def test_roll(self):
        from pulse import extend
        a=[[i*60000,2,4,1,3,12,(i+1)*60000-1] for i in range(15)]
        for n in [5,15]:
            output=extend([[-1,0,0,0,0,0,-1]],a,n,900000)
            self.assertEqual(output[-1],[900000-n*60000,2,4,1,3,12*n,899999])
    def test_market_flags(self):
        x=dict(meta,status='SETTLING')
        self.assertEqual(len(universe(dict(symbols=[meta,x]))),1)
        self.assertFalse(universe(dict(symbols=[x])))
if __name__=='__main__': unittest.main()
