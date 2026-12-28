import unittest,threading,time,tempfile
from pathlib import Path
from unittest.mock import patch
import pulse as p
from test_group import Client
from candles import matches

class TradeChanges(unittest.TestCase):
    def test_partial(self):
        self.assertEqual(matches('et',['ETCUSDT','ETHUSDT','BETHUSDT','BTCUSDT']),['ETCUSDT','ETHUSDT','BETHUSDT'])
        self.assertEqual(matches('eth/usdt',['ETHUSDT','BTCUSDT']),['ETHUSDT'])
    def test_caps(self):
        for limit in (10,20,40,50,75):
            for requested in (0,20):
                m=Client(1,limit)
                orig=m.auth
                def auth(k,*a,**kw):
                    r=orig(k,*a,**kw)
                    return r[0] if k=='leverageBracket' else r
                m.auth=auth
                order=dict(symbol='X',entry=1,q='10',sl='.99')
                p.configure(m,order,p.Settings('CROSSED',requested))
                self.assertEqual(order['lev'],min(requested or limit,limit))
    def test_unsafe(self):
        m=Client(1,75)
        m.mode="live"
        with self.assertRaises(p.Halt):p.configure(m,dict(symbol='X',entry=1,q='10',sl='.98'),p.Settings(lev=0))
        self.assertEqual(len(m.calls),1)
    def test_fee(self):
        pos=dict(symbol='X',d=1,q='3')
        row=dict(symbol='X',time=100000,markPrice=10,lastFundingRate=-.001,nextFundingTime=110000)
        self.assertAlmostEqual(p.funding_estimate(pos,row,100)[1],.03)
        self.assertAlmostEqual(p.funding_estimate(dict(pos,d=-1),row,100)[1],-.03)
        for t in [110,90,200]:self.assertIsNone(p.funding_estimate(pos,row,t))
        self.assertIsNone(p.funding_estimate(pos,dict(row,lastFundingRate='nan'),100))
        self.assertIsNone(p.funding_estimate(pos,dict(row,nextFundingTime=900000),160))
    def test_offline(self):
        with patch.object(p.API,'call',side_effect=AssertionError):
            self.assertEqual(len(p.rehearsal_checks()),3)
    def make_api(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        m=p.API('paper')
        m.file=Path(tmp.name)/'state'
        m.mark=lambda s:10
        m.exit_minutes=30
        m.style=0
        m.shutdown=threading.Event()
        m.num=1
        m.session=p.Session()
        pos=dict(tag='xx',symbol='X',d=1,lev=3,q='1',entry=10,tp='12',sl='8',opened=time.time()-1900,phase='paper')
        m.st=dict(pos=pos,balance=50,start=50,losses=0,cool=0)
        m.session.signals['X']=dict(symbol='X',end_ms=m.now()-3000,eligible=True,status='ok',
             close_5m=10,close_15m=10,ema9_5m=11,ema21_5m=12,ema9_15m=11,ema21_15m=12,rsi14_1m=40)
        return m
    def test_auto(self):
        m=self.make_api()
        p.check(m)
        self.assertFalse(m.st['pos'])
        self.assertEqual(m.st['history'][0]['reason'],'趋势反转')
        self.assertTrue(58<m.st['cool']-time.time()<=60)
        p.check(m)
        self.assertEqual(len(m.st['history']),1)
    def test_skip(self):
        for case in ('stale','stop','off','young','pending','trend','missing'):
            m=self.make_api()
            if case=='stale':m.session.signals['X']['end_ms']-=60000
            if case=='stop':m.shutdown.set()
            if case=='off':m.exit_minutes=0
            if case=='young':m.st['pos']['opened']=time.time()-600
            if case=='pending':m.session.pending.add('xx')
            if case=='trend':m.session.signals['X']['ema21_15m']=8
            if case=='missing':m.mark=lambda _:(_ for _ in ()).throw(TimeoutError())
            p.check(m)
            self.assertIsNotNone(m.st['pos'],case)
    def test_exchange_exit(self):
        m=self.make_api()
        m.mode='demo'
        m.st['pos']['phase']='protected'
        orders=[]
        m.balance=lambda:(50,50)
        m.positions=lambda:[] if orders else [dict(symbol='X',positionAmt='1',positionSide='LONG',markPrice='10')]
        def auth(path,*args,**kw):
            if path=='openAlgoOrders':return [dict(clientAlgoId='xx'+k,algoId=k) for k in ('sl','tp')]
            if path=='order':
                orders.append(kw)
                return dict(status='FILLED',executedQty='1',orderId=1)
            self.assertEqual(path,'algoOrder')
        m.auth=auth
        p.check(m)
        p.check(m)
        self.assertEqual([o['side'] for o in orders],['SELL'])
        self.assertEqual(m.st['history'][0]['reason'],'趋势反转')
