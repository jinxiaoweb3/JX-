import unittest,time,os,tempfile
from unittest.mock import patch
from pathlib import Path
from decimal import Decimal as D
import alerts,desktools,pulse as p
from test_group import Client
from test_pulse import meta

class Margin(unittest.TestCase):
    def setUp(self):
        self.meta=dict(meta,symbol='X',filters=[dict(x,minPrice='0.000001',maxPrice='9999999') if x['filterType']=='PRICE_FILTER' else x for x in meta['filters']])
    def order(self,budget=3,price=1):
        return dict(symbol='X',entry=price,d=1,sizing=(self.meta,.01,budget))
    def test_diff_accounts(self):
        cfg=p.Settings('CROSSED',125,'usdt',2,budget=3,day_limit=4,fixed=2)
        for lev in (10,20,40,50,75):
            a=Client(1,lev)
            order=self.order()
            p.configure(a,order,cfg)
            self.assertEqual(int(order['q']),lev*2)
            self.assertEqual(order['lev'],lev)
            self.assertNotIn('sizing',order)
            self.assertAlmostEqual((float(order['tp'])-1)*float(order['q']),2,delta=.001)
    def test_default(self):
        self.assertEqual(p.plan(self.meta,1,1,.01,.25)['q'],'15')
    def test_budget(self):
        for v in [-1,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):p.Settings(fixed=v)
        a=Client(1,50)
        a.mode="live"
        with self.assertRaisesRegex(p.Halt,'预算'):p.configure(a,self.order(.25),p.Settings('CROSSED',50,fixed=2))
        self.assertEqual([x[0] for x in a.calls],['leverageBracket'])
        with self.assertRaises(p.Halt):p.configure(a,self.order(),p.Settings('CROSSED',50,fixed=.01))
    def test_rounding_and_tiers(self):
        levels=[(0,100,75,.005),(100,500,40,.01)]
        item=self.order(price=3)
        lev,_=p.size_fixed(item,p.Settings('CROSSED',125,fixed=4),levels)
        self.assertEqual((lev,item['q']),(40,'53'))
        self.assertLessEqual(D(item['q'])*3/lev,4)
    def test_paper(self):
        m=p.API('paper')
        m.session=p.Session()
        m.session.tiers.snapshot=(time.time(),{'X':[(0,500,50,.005)]})
        m.st=dict(balance=50)
        m.call=lambda *a,**kw:dict(askPrice=1,bidPrice=.9999)
        m.now=lambda:130000
        row=dict(symbol='X',close=1,gap=.01,side=-1)
        cfg=p.Settings('CROSSED',125,budget=2,day_limit=5,fixed=2)
        proto=p.choose(m,2,(120000,[(row,self.meta)]),cfg)
        p.configure(m,proto,cfg)
        self.assertEqual(proto['q'],'100')
        self.assertIsNone(p.choose(m,.25,(120000,[(row,self.meta)]),cfg))

class Coverage(unittest.TestCase):
    def test_all(self):
        base=dict(meta,marginAsset='USDT')
        um={'symbols':[base,dict(base,symbol='DEFUSDT'),dict(base,symbol='NEXTUSDT',status='PENDING_TRADING'),dict(base,symbol='OTHER',marginAsset='USDC')]}
        cm={'symbols':[dict(base,symbol='BTCUSD_PERP',contractStatus='TRADING')]}
        with patch.object(p.API,'call',side_effect=[um,cm]):
            rows,info=desktools.coverage({'ABCUSDT':[(0,1000,40,.01)]})
        self.assertEqual(len(rows),4)
        self.assertIn('1/2',info)
        self.assertEqual([r[-1] for r in rows],['已匹配','缺档位','仅分析','仅分析'])
        with patch.object(p.API,'call',side_effect=[um,TimeoutError()]):
            rows,info=desktools.coverage({})
            self.assertIn('CM 目录不完整',info)

class HookTests(unittest.TestCase):
    def setUp(self):
        self.items=[('https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=example'+str(n),'') for n in range(10)]
        self.items[2]=('https://oapi.dingtalk.com/robot/send?access_token=example2','dummy')
    def test_limits(self):
        self.assertEqual(len(alerts.validate(self.items)),10)
        with self.assertRaises(ValueError):alerts.validate(self.items+[self.items[0]])
        with self.assertRaises(ValueError):alerts.validate(self.items[:2]*2)
    def test_delivery(self):
        c=alerts.Channel()
        c.apply(self.items,True,False)
        c.emit('【模拟】开仓')
        self.assertTrue(c.pending.empty())
        def fake(pair,msg):
            if pair==self.items[3]:raise TimeoutError()
        with patch.object(alerts,'post',side_effect=fake) as post:
            c.deliver(c.generation,c.entries,'fixture')
            self.assertEqual(post.call_count,10)
            self.assertIn('9/10',c.status)
            gen=c.generation
            c.set(None)
            c.deliver(gen,c.entries,'stale')
            self.assertEqual(post.call_count,10)
    def test_failed_write(self):
        c=alerts.Channel()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'store.dpapi'
            path.write_bytes(b'old')
            with patch.object(alerts,'protect',side_effect=OSError()):
                with self.assertRaises(OSError):c.save(path,self.items,True,True)
            self.assertEqual(path.read_bytes(),b'old')
            self.assertIsNone(c.config)
    @unittest.skipUnless(os.name=='nt','Windows user DPAPI')
    def test_dpapi(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'store.dpapi'
            alerts.Channel().save(path,self.items,True,False)
            self.assertNotIn(b'example',path.read_bytes())
            c=alerts.Channel()
            c.restore(path)
            self.assertEqual(c.config,tuple(self.items))
            self.assertFalse(c.paper)
            c.save(path,self.items[:3],False,True)
            other=alerts.Channel()
            other.restore(path)
            self.assertIsNone(other.config)
            self.assertEqual(len(other.entries),3)
            other.save(path,[],False,False)
            self.assertFalse(path.exists())
