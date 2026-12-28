import unittest,tempfile,subprocess,sys
from pathlib import Path
from unittest.mock import patch
import pulse as p
from concurrent.futures import ThreadPoolExecutor

class Portfolio(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.api=p.API('paper')
        self.api.session=p.Session()
        self.api.session.tiers.snapshot=(p.time.time(),{x:[(0,1000,50,.005)] for x in ('AAA','BBB','CCC')})
        self.api.file=self.folder/'state.json'
        self.api.num=1
        self.api.st=dict(start=50,balance=50,pos=None,losses=0,cool=0)
        self.settings=p.Settings(slots=2,budget=.35,day_limit=.50)
    def order(self,symbol):
        return dict(symbol=symbol,entry=1,q='10',sl='.98',tp='1.04',d=1,phase='pending')
    def submit(self,symbol):
        with ThreadPoolExecutor(1) as pool:p.execute(pool,[self.api],self.order(symbol),self.settings,lambda:False)
    def test_multiple(self):
        self.submit('AAA')
        self.submit('AAA')
        self.assertEqual(len(p.holdings(self.api.st)),1)
        self.submit('BBB')
        self.submit('CCC')
        self.assertEqual([v['symbol'] for v in p.holdings(self.api.st)],['AAA','BBB','CCC'])
        self.assertFalse(p.ready(self.api.st,self.settings))
        self.api.mark=lambda s:1.04 if s=='AAA' else 1.
        p.check(self.api)
        self.assertEqual([v['symbol'] for v in p.holdings(self.api.st)],['BBB','CCC'])
        self.assertGreater(self.api.st['balance'],50)
        self.api.session.mark_cache.clear()
        self.api.mark=lambda _:0.98
        p.check(self.api)
        self.assertFalse(p.holdings(self.api.st))
    def test_risk(self):
        self.assertEqual(p.risk(self.api.st,self.settings),.35)
        self.submit('AAA')
        self.assertAlmostEqual(p.risk(self.api.st,self.settings),.27)
        self.api.st['balance']=49.7
        self.assertEqual(p.risk(self.api.st,self.settings),0)
        for kw in [dict(slots=0),dict(slots=11),dict(budget=-1),dict(day_limit=float('nan')),dict(budget=2,day_limit=1)]:
            with self.assertRaises(ValueError):p.Settings(**kw)
    def test_existing_guard(self):
        m=self.api
        self.submit('AAA');self.submit('BBB')
        m.mode='demo'
        for t in p.holdings(m.st):t['phase']='protected'
        m.positions=lambda:[dict(symbol='BBB',positionSide='LONG',positionAmt='10')]
        m.balance=lambda:(50.35,47)
        orders={t['symbol']:[dict(symbol=t['symbol'],clientAlgoId=t['tag']+k,algoId=t['symbol']+k) for k in ('sl','tp')] for t in p.holdings(m.st)}
        removed=[]
        def auth(path,method='GET',**kwargs):
            if method=='DELETE':removed.append(kwargs['algoId'])
            elif path=='openAlgoOrders':return orders[kwargs['symbol']]
            else:self.fail(path)
        m.auth=auth
        p.check(m)
        self.assertEqual(removed,['AAAsl','AAAtp'])
        self.assertEqual(m.st['pos']['symbol'],'BBB')
    def test_single_instance(self):
        code="""from app import WindowLock
from pathlib import Path
import sys
x=WindowLock(Path(sys.argv[1]))
print(x.acquire(),flush=True)
input()
x.close()
"""
        import os
        env=dict(os.environ,LOCALAPPDATA=str(self.folder))
        with subprocess.Popen([sys.executable,'-c',code,str(self.folder)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(),'True')
                second=subprocess.check_output([sys.executable,'-c',code,str(self.folder)],input='\n',text=True,env=env)
                self.assertEqual(second.strip(),'False')
                self.assertTrue((self.folder/'activate.flag').exists())
            finally:proc.communicate('\n',timeout=5)
        self.assertEqual(subprocess.check_output([sys.executable,'-c',code,str(self.folder)],input='\n',text=True,env=env).strip(),'True')
