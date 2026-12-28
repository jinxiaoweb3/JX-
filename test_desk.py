import unittest,tempfile,threading
from unittest.mock import patch
from pathlib import Path
import pulse as p
import test_pulse as sample
class Desk(unittest.TestCase):
    def test_readonly(self):
        calls=[]
        def fake(self,path,method='GET',*args,**kw):
            calls.append((method,path))
            return {'serverTime':self.now()} if path=='time' else [dict(asset='USDT',accountAlias=self.key,balance='40',availableBalance='21')]
        with patch.object(p.API,'call',fake):
            self.assertEqual(p.read_balances('live',[('T',b'123'),('B',b'456')]),[(40.,21.)]*2)
            self.assertEqual(calls,[('GET','time'),('GET','v3/balance')]*2)
    def test_rehearsal(self):
        with patch.object(p.API,'call',side_effect=AssertionError()):
            self.assertEqual(len(p.rehearsal()),2)
    def test_slow_fresh(self):
        api=p.API('paper')
        api.now=lambda:125000
        scanner=p.Scanner(api)
        fixture=dict(eligible=True,status='ok',side=1,score=10)
        def inspect(job):
            self.assertEqual(job[-1],120000)
            return dict(fixture,side=0)
        scanner.inspect=inspect
        self.assertEqual(scanner.recheck([fixture],[('UM','X',{},0)]),(120000,[]))
    def test_paper_cycle(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'ROOT',Path(tmp)):
            m=p.API('paper')
            m.st=dict(balance=50,pos=None,losses=0,start=50,cool=0)
            m.file=p.ROOT/'paper.json'
            m.session=p.Session()
            m.session.tiers.snapshot=(p.time.time(),{'ABCUSDT':[(0,500,50,.005)]})
            m.num=1
            m.now=lambda:65000
            m.call=lambda *args,**kw:dict(askPrice='.01',bidPrice='.009999')
            r=dict(side=1,close=.01,gap=.01,symbol='ABCUSDT')
            order=p.choose(m,.25,(60000,[(r,sample.meta)]))
            with p.ThreadPoolExecutor(1) as pool:
                p.execute(pool,[m],order,p.Settings(),lambda:False)
            self.assertEqual(m.st['pos']['phase'],'paper')
            m.mark=lambda s:float(order['tp'])
            p.check(m)
            self.assertIsNone(m.st['pos'])
            self.assertGreater(m.st['balance'],50)
