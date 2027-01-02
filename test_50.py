import unittest,os,time,threading
from types import SimpleNamespace as Obj
from unittest.mock import patch
import insights as i,pulse

T=int(time.time()//60*60)-36000
def record(n,t,body=None):
    return dict(source='Square',author=str(n),id=n,time=t,text=body or '看多 $BTC 观点 '+str(n))
def bars(t):
    return [[k*1000,100,105,95,100 if j==0 else 101,10,(k+60)*1000-1] for j in range(16) for k in [t+60*(j+1)]]

class StudyTests(unittest.TestCase):
    def setUp(self):
        self.s=i.Study(':memory:')
        self.addCleanup(self.s.db.close)
    def test_parse(self):
        for body in ['BTCUSDT 看多 ETHUSDT','BTCUSDT 看多看空','不要做多 $BTC','如果上涨 做多 $BTC','看空 BTCUSDT？','BTCUSDT 横盘']:
            self.assertIsNone(i.parse(record(1,T,body),T))
        self.assertEqual(i.parse(record(1,T,'short BTC/USDT'),T)[4:6],('BTCUSDT',-1))
        self.assertIsNone(i.parse(record(1,T),T+900))
        self.assertIsNone(i.parse(record(1,T),T-1))
    def test_duplicate(self):
        a=record(1,T)
        self.assertEqual(self.s.ingest([a,a,record(2,T,a['text']),dict(record(3,T),author='1')],T),1)
    def test_prices(self):
        self.s.ingest([record(1,T)],T+1)
        for data,end in [(bars(T)[1:],1020),(bars(T),1019),(bars(T)[:5]+bars(T)[6:],1020)]:
            self.s.observe('BTCUSDT',data,(T+end)*1000)
            self.assertEqual(self.s.snapshot()[0][0][3],0)
        self.s.observe('BTCUSDT',bars(T),(T+1020)*1000)
        self.assertAlmostEqual(self.s.snapshot()[0][0][-1],.0086)
    def test_gate(self):
        s=self.s
        for k in range(10):
            t=T+1800*k
            s.ingest([record(k,t)],t+1)
            s.observe('BTCUSDT',bars(t),(t+1020)*1000)
        now=t+1230
        s.ingest([record(20,now),record(21,now)],now)
        check=lambda t:s.decision('BTCUSDT',1,t)[0]
        self.assertFalse(check(now-1))
        self.assertTrue(check(now))
        self.assertFalse(check(now+900))
        s.ingest([record(22,now,'做空 BTCUSDT')],now)
        self.assertFalse(check(now))
    def test_execution(self):
        self.s.strict=True
        for mode in ('live','demo','paper'):
            api=Obj(session=Obj(study=self.s),mode=mode,now=lambda:T*1000)
            scanner=Obj(api=api,session=api.session,ai=True)
            self.assertEqual(pulse.Scanner.screen(scanner,T*1000,[(dict(symbol='BTCUSDT',side=1),{})]),[])
            pulse.execute(None,[api],dict(symbol='BTCUSDT',d=1),Obj(ai=True),None)
    @patch('insights.api')
    def test_question(self,api):
        ctx=i.public_context(dict(symbol='BTCUSDT',close=123,end_ms=100,secret='private',balance=12345))
        api.return_value={'output':[dict(type='message',content=[dict(type='output_text',text='OK')])]}
        self.assertEqual(i.ask('key','分析',ctx),'OK')
        data=api.call_args.args[2]
        self.assertFalse(data['store'])
        self.assertNotIn('tools',data)
        for word in ('private','balance','secret'):self.assertNotIn(word,str(data))
        with self.assertRaises(ValueError):i.ask('key','api_key=secret')
        self.assertEqual(api.call_count,1)
    @patch('insights.api')
    def test_x(self,api):
        api.return_value=dict(data=[dict(author_id='4',text='long $BTC',id='5',created_at='2026-01-01T00:00:00Z')])
        self.assertEqual(i.get_x('token',['alpha'])[0]['source'],'X')
        with self.assertRaises(ValueError):i.get_x('token',['alpha OR btc'])
    @unittest.skipUnless(os.name=='nt' or os.getenv('DISPLAY'),'requires desktop')
    def test_window(self):
        import tkinter as tk,insightui
        import gc
        self.addCleanup(gc.collect)
        from tkinter import ttk
        root=tk.Tk()
        self.addCleanup(root.destroy)
        app=Obj(root=root,study=self.s,session=Obj(),mode=tk.StringVar(value='本地模拟'),table=ttk.Treeview(root))
        w=insightui.panel(app)
        root.update_idletasks()
        self.assertIs(app.session.study,self.s)
        w.destroy()

class WideCoverage(unittest.TestCase):
    @patch('insights.api',return_value={})
    def test_search(self,api):
        i.get_x('key',[],['AUSDT']*12+['ZEBRAUSDT'],12)
        params=api.call_args.args[2]
        self.assertIn('ZEBRAUSDT',params['query'])
        self.assertIn('币圈',params['query'])
        self.assertNotIn('from:',params['query'])
        self.assertLessEqual(len(params['query']),512)
        i.get_x('key',[],['A'*18+'USDT']*12)
        self.assertLessEqual(len(api.call_args.args[2]['query']),512)
        i.get_x('key',['alpha'])
        self.assertNotIn('币圈',api.call_args.args[2]['query'])
    def test_neutral(self):
        s=i.Study(':memory:')
        self.addCleanup(s.db.close)
        s.markets({'JXCOINUSDT'})
        data=[record(1,T,'比特币出现巨鲸转入'),record(2,T,'BTC ETH 看多'),record(3,T,'监管动态'),record(4,T,'JXCOIN 上线')]
        self.assertEqual(s.ingest(data+data,T),0)
        self.assertEqual(s.trends(T)[0],4)
        self.assertIn(('JXCOINUSDT',1),s.trends(T)[2])
        self.assertFalse(s.trends(T+3601)[0])
        s.observe('BTCUSDT',bars(T),(T+1020)*1000)
        self.assertFalse(s.reactions(T+1019))
        row,=s.reactions(T+1020)
        self.assertEqual(row[:2],('链上',1))
        self.assertAlmostEqual(row[2],.01)
        self.assertFalse(s.snapshot()[0])
    def test_symbols(self):
        for src in ['News','Weibo','AICoin','Telegram','Discord','BlockBeats','Reddit']:
            self.assertEqual(i.parse(dict(record(1,T,'看涨以太坊'),source=src),T)[4],'ETHUSDT')
        self.assertIsNone(i.parse(record(1,T,'做多 BTCUSDT 和以太坊'),T))
        self.assertIsNone(i.parse(record(1,T,'not bullish #BTC'),T))
