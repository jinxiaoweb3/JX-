import unittest,tempfile,time,json
from pathlib import Path
from unittest.mock import Mock,patch
import pulse as p
class Positions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.m=p.API('paper')
        self.m.num=1
        self.m.file=self.folder/'one.json'
        self.p=dict(tag='p1',symbol='TESTUSDT',q='2',entry=100.,lev=4,d=1,sl='90',tp='120',phase='paper',open_id=1)
        self.m.st=dict(pos=self.p,balance=50,losses=0)
    def test_quote(self):
        p.update_quote(self.p,105)
        self.assertEqual((self.p['margin_used'],self.p['pnl'],self.p['roe']),(50,10,20))
        self.p['d']=-1
        p.update_quote(self.p,105)
        self.assertEqual(self.p['roe'],-20)
    def test_manual_one(self):
        m=self.m
        m.st['additional']=[dict(self.p,tag='other',symbol='XUSDT')]
        m.mark=lambda s:103
        session=p.Session()
        session.commands.put((m.file,'p1',time.monotonic()+5))
        p.commands(session,[m])
        st=json.loads(m.file.read_text())
        self.assertEqual(st['pos']['tag'],'other')
        self.assertEqual(st['history'][0]['reason'],'手动')
        self.assertAlmostEqual(st['history'][0]['net'],st['balance']-50)
        self.assertFalse(p.manual(m,'p1',time.monotonic()+1))
        self.assertEqual(len(m.st['history']),1)
    def test_market_close(self):
        m=self.m
        m.mode='demo'
        self.p['phase']='protected'
        m.positions=Mock(side_effect=[[dict(symbol='TESTUSDT',positionAmt='2',positionSide='LONG')],[],[]])
        m.balance=lambda:(56,56)
        m.auth=Mock(side_effect=[dict(orderId=6,status='FILLED',executedQty='2'),[]])
        with patch('pulse.time.sleep'):p.manual(m,'p1',time.monotonic()+2)
        call=m.auth.call_args_list[0]
        self.assertEqual((call.kwargs['side'],call.kwargs['positionSide'],call.kwargs['quantity']),('SELL','LONG','2'))
        self.assertEqual(m.st['history'][0]['exit_id'],6)
        self.assertIsNone(m.st['pos'])
    def test_duplicate_after_timeout(self):
        m=self.m
        m.mode='demo'
        self.p['phase']='protected'
        m.positions=lambda:[dict(symbol='TESTUSDT',positionAmt='2',positionSide='LONG')]
        m.auth=Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):p.manual(m,'p1',time.monotonic()+2)
        with self.assertRaises(p.Halt):p.manual(m,'p1',time.monotonic()+2)
        m.auth.assert_called_once()
    def test_fills(self):
        def row(i,side,q,price,pnl):
            return dict(symbol='TESTUSDT',positionSide='LONG',id=i,orderId=min(i,2),side=side,
                time=i*1000,price=str(price),qty=str(q),realizedPnl=str(pnl),commissionAsset='USDT',commission='0.1')
        r=p.trade_record(self.p,None,None,'已平仓')
        rows=[row(1,'BUY',2,100,0),row(2,'SELL',1,104,4)]
        self.m.auth=lambda *a,**k:rows
        self.assertFalse(p.reconcile(self.m,r))
        rows.append(row(3,'SELL',1,106,6))
        self.assertTrue(p.reconcile(self.m,r))
        self.assertEqual((r['exit'],r['net']),(105,9.7))
    def test_win_rate(self):
        self.assertEqual(p.summary([{'net':v} for v in (None,1,-.25)]),(.75,50,2))
        self.assertEqual(p.summary([]),(0,None,0))
