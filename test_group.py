import unittest,tempfile,threading
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import pulse as p
class Client:
    def __init__(self,i,maxlev=20):
        self.num=i
        self.mode='demo'
        self.st={'balance':50,'pos':None}
        self.file=p.ROOT/str(i)
        self.maxlev=maxlev
        self.calls=[]
    def clean(self):pass
    def sync(self):pass
    def balance(self):return 50,50
    def auth(self,path,*args,**kwargs):
        self.calls.append((path,kwargs))
        if path=='leverageBracket':return [dict(symbol='X',brackets=[dict(notionalFloor=0,notionalCap=500,initialLeverage=self.maxlev,maintMarginRatio=.005)])]
        if path=='leverage':return kwargs
class Group(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=patch.object(p,'ROOT',Path(tmp.name))
        root.start()
        self.addCleanup(root.stop)
        self.team=[Client(1,50),Client(2,20)]
        self.proto=dict(symbol='X',entry=1,q='10',sl='0.99',d=1,tp='1.02',phase='pending')
    def run_group(self):
        with ThreadPoolExecutor(2) as pool:
            p.execute(pool,self.team,self.proto,p.Settings('CROSSED',0),lambda:False)
    def test_max(self):
        for api in self.team:
            p.configure(api,self.proto,p.Settings('CROSSED',0))
            self.assertEqual(self.proto['lev'],api.maxlev)
            self.assertEqual(api.calls[1][1]['marginType'],'CROSSED')
        p.configure(api,self.proto,p.Settings('ISOLATED',1))
        self.assertEqual(self.proto['lev'],1)
        self.assertEqual(api.calls[-2][1]['marginType'],'ISOLATED')
    def test_target(self):
        item=dict(self.proto,type='pct',target=2,tick='0.001',minPrice='0.001',maxPrice='100')
        p.set_target(item)
        self.assertEqual(float(item['tp']),1.02)
        item.update(type='usdt',target=.3,d=-1)
        p.set_target(item)
        self.assertEqual(float(item['tp']),.97)
    def test_daily(self):
        state=dict(balance=51,start=50,pos=None,cool=0,losses=0)
        self.assertFalse(p.ready(state,p.Settings(daily=1)))
        self.assertTrue(p.ready(state,p.Settings(daily=2)))
        with self.assertRaises(ValueError):p.Settings(daily=float('nan'))
    def test_rejection(self):
        self.team[1].clean=lambda:(_ for _ in ()).throw(p.Halt('mock'))
        with patch.object(p,'send') as send:
            self.run_group()
            send.assert_not_called()
    def test_parallel(self):
        gate=threading.Barrier(2,timeout=3)
        def submit(api,item,*_):
            gate.wait()
            item['phase']='protected'
        with patch.object(p,'enter',submit):self.run_group()
        a,b=[m.st['pos'] for m in self.team]
        self.assertEqual([a['phase'],b['phase']],['protected']*2)
        self.assertNotEqual(a['tag'],b['tag'])
    def test_partial(self):
        def submit(api,item,*_):
            if api.num==2:raise p.Reject(-1)
            item['phase']='protected'
        with patch.object(p,'enter',submit):self.run_group()
        self.assertTrue((p.ROOT/'PAUSE').exists())
        self.assertEqual(self.team[0].st['pos']['phase'],'protected')
        self.assertEqual(self.team[1].st['pos']['phase'],'pending')
    def test_duplicate(self):
        with patch.object(p.API,'sync'),patch.object(p.API,'clean'),patch.object(p.API,'balance',lambda a:(50,50)),patch.object(p.API,'alias','same',create=True):
            with self.assertRaisesRegex(p.Halt,'重复'):p.run('demo',[('test1',b'aaa'),('test2',b'bbb')])
