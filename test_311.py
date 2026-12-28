import json,time,unittest,threading
from unittest.mock import patch
from decimal import Decimal as D
import marketintel as mi, pulse as p, strategies as st
from test_pulse import rows,meta

def public(symbol,n):
    return dict(symbol=symbol,brackets=[
        dict(bracketNotionalFloor=0,bracketNotionalCap='100',maxOpenPosLeverage=n,bracketMaintenanceMarginRate='.005'),
        dict(bracketNotionalFloor=100,bracketNotionalCap=1000,maxOpenPosLeverage=5,bracketMaintenanceMarginRate='.05')])

class Tiers(unittest.TestCase):
    def setUp(self):
        self.api=a=p.API('paper')
        a.session=p.Session()
        a.st=dict(balance=50,pos=None)
        book=mi.parse({'data':[public(s+'USDT',n) for s,n in zip(['AT','B','C','D','E'],[50,75,40,10,20])]})
        a.session.tiers.snapshot=(time.time(),book)
    def test_paper(self):
        for sym,n in zip(['AT','B','C','D','E'],[50,75,40,10,20]):
            for lev in (125,20,0,3):
                order=dict(symbol=sym+'USDT',entry=1,q='10',sl='.99')
                p.configure(self.api,order,p.Settings('CROSSED',lev))
                self.assertEqual(order['lev'],min(lev or n,n))
                p.update_quote(order|dict(d=1),1.)
    def test_boundary(self):
        t=self.api.session.tiers
        self.assertEqual(t.get('ATUSDT',D('99.99'))[0],50)
        self.assertEqual(t.get('ATUSDT',D('100'))[0],5)
        self.assertIsNone(t.get('ATUSDT',D('1000')))
    def test_missing(self):
        order=dict(symbol='UNKNOWNUSDT',entry=1,q='10',sl='.99')
        with self.assertRaises(p.Halt):p.configure(self.api,order,p.Settings('CROSSED',125))
        self.api.session.tiers.snapshot=(time.time()-901,self.api.session.tiers.snapshot[1])
        with self.assertRaises(p.Halt):p.configure(self.api,dict(order,symbol='ATUSDT'),p.Settings('CROSSED',125))
    def test_formats(self):
        book=mi.parse([dict(symbol='ATUSDT',brackets=[dict(notionalFloor=0,notionalCap=300,initialLeverage=20,maintMarginRatio='.02')])])
        self.assertEqual(book['ATUSDT'][0][2],20)
        self.assertEqual(mi.parse({'data':{'ATUSDT':public('ATUSDT',50)['brackets']}})['ATUSDT'][0][2],50)
        for x in ([],[public('ATUSDT',0)],[public('ATUSDT',50),public('ATUSDT',75)]):
            with self.assertRaises(ValueError):mi.parse(x)
    def test_readonly(self):
        with patch.object(mi,'read',side_effect=[b'{"serverTime":1000}',json.dumps([public('ATUSDT',50)]).encode()]) as f:
            self.assertEqual(mi.download(('fixture','dummy'))['ATUSDT'][0][2],50)
            self.assertTrue(f.call_args.args[0].startswith('https://fapi.binance.com/fapi/v1/leverageBracket?'))
            self.assertNotIn('dummy',f.call_args.args[0])
    def test_precheck(self):
        with patch.object(self.api,'call',side_effect=AssertionError):
            self.api.now=lambda:120000
            self.assertIsNone(p.choose(self.api,.25,(120000,[({'symbol':'NOUSDT'},meta)]),p.Settings(lev=125)))

class Feeds(unittest.TestCase):
    def test_oi(self):
        a=[dict(symbol='ATUSDT',timestamp=t,sumOpenInterest=n) for t,n in [(300000,100),(600000,101),(900000,200)]]
        self.assertAlmostEqual(mi.oi_delta(a,'ATUSDT',660000),1)
        for raw in [a[:1],a[:1]+a[-1:],a[1:],[]]:
            with self.assertRaises(ValueError):mi.oi_delta(raw,'ATUSDT',660000)
        with self.assertRaises(ValueError):mi.oi_delta(a,'ATUSDT',2000000)
    def test_sources(self):
        rss='<rss><channel><item><title>交易所上线 AT</title><pubDate>Tue, 24 Mar 2026 14:02:28 +0800</pubDate></item></channel></rss>'
        with patch.object(mi,'read',return_value=rss.encode()):
            self.assertEqual(mi.headlines('律动',('test',))[0][1],'交易所上线 AT')
        with patch.object(mi,'read',return_value=b'{"code":"0","data":{"list":[{"timestamp":20,"title":"test"}]}}'):
            self.assertEqual(mi.headlines('AiCoin',('id','test')),[(20,'test')])
    def test_conflict(self):
        a=(900,'交易所上线 AT')
        b=(940,'AT 遭攻击')
        for data,v in [([a],1),([b],-1),([a,b],2),([(900,'CAT 被盗')],0),([(1,'AT 回购')],0),([(900,'传闻 AT 回购')],0)]:
            self.assertEqual(mi.classify('ATUSDT',data,1000),v)
        n=mi.News()
        n.sources=('律动',)
        n.items['律动']=(900,[a])
        self.assertIsNone(n.vote('ATUSDT',1001))
    def test_confirmation(self):
        rule=st.PRESETS[7]
        for d in (1,-1):
            self.assertTrue(st.confirmed(rule,d,.4,d))
            for oi,v in [(.1,d),(.4,-d),(.4,0),(.4,2),(None,d),(.4,None)]:
                self.assertFalse(st.confirmed(rule,d,oi,v))
    def test_signals(self):
        for d in (1,-1):
            a=rows(d)
            for style in (4,6,7):
                self.assertEqual(p.metrics(a,a,a,st.PRESETS[style],d,d*6)['side'],d)
            a[-2][4]-=d
            self.assertEqual(p.metrics(a,rows(d),rows(d),st.PRESETS[5],d,d*6)['side'],d)
    def test_filter(self):
        api=p.API('paper')
        scanner=p.Scanner(api)
        scanner.rule=st.PRESETS[7]
        scanner.ranks={'ABCUSDT':(1,6)}
        scanner.session=p.Session()
        scanner.fetch=lambda *args:rows(1)
        scanner.session.news.vote=lambda *_:1
        for oi,d in [(None,0),(.1,0),(.5,1)]:
            scanner.interest.get=lambda *_:oi
            row=scanner.inspect(('UM','ABCUSDT',dict(meta,marginAsset='USDT'),120000))
            self.assertEqual(row['side'],d)
