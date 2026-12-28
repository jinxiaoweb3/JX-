import unittest,time,socket,ssl,threading,urllib.error
from unittest.mock import patch,Mock
from concurrent.futures import ThreadPoolExecutor
import pulse,quotes,alerts,desktools

class Quotes(unittest.TestCase):
    def setUp(self):
        self.feed=quotes.Quotes()
        self.feed.watch(['X'])
        self.order=dict(symbol='X',entry=100.,q='3',d=-1,lev=4,phase='protected',mark=100.,quoted=time.time())
    def accept(self,e='aggTrade',value='104',ts=99999,s='X'):
        self.feed.accept(dict(s=s,e=e,p=value,E=ts),100000)
    def test_price_types(self):
        self.accept()
        self.accept('markPriceUpdate','98')
        last,mark,_,_=quotes.projection(self.order,self.feed,{},time.time())
        self.assertEqual((last,mark),(104,98))
        self.assertEqual(quotes.estimate(self.order,last),(-12,-16))
        self.assertEqual(quotes.estimate(self.order,mark),(6,8))
        self.assertNotIn('pnl',self.order)
    def test_old_data(self):
        self.accept(ts=80000)
        self.accept(value='nan')
        self.accept(ts=110000)
        self.accept(s='Y')
        self.assertFalse(self.feed.data)
        self.accept()
        self.accept(value='8',ts=99998)
        self.assertEqual(self.feed.read('X','last')[0],104)
        self.assertIsNone(quotes.projection(self.order,self.feed,{},time.time()+20)[1])
        self.feed.watch([])
        self.assertFalse(self.feed.data)
    def test_unverified(self):
        self.accept('markPriceUpdate','98')
        self.order.update(manual_pending=True)
        self.assertIsNone(quotes.projection(self.order,self.feed,{},time.time())[1])
    def test_ten_accounts_share_one_snapshot(self):
        session=pulse.Session()
        api=Mock()
        api.mark.return_value=123
        with ThreadPoolExecutor(10) as pool:
            results=list(pool.map(lambda _:session.paper_mark(api,'X'),range(10)))
        self.assertEqual(results,[123]*10)
        api.mark.assert_called_once_with('X')
        session.feed=self.feed
        self.accept('markPriceUpdate','98')
        self.assertEqual(session.paper_mark(api,'X'),98)
        api.mark.assert_called_once()

class Delivery(unittest.TestCase):
    def test_reason(self):
        for error,label in [(socket.gaierror(1,'private'),'DNS'),(ssl.SSLError('private'),'TLS'),(TimeoutError(),'超时'),(ConnectionResetError(),'重置')]:
            e=urllib.error.URLError(error)
            e.operation='GET premiumIndex'
            self.assertIn(label,pulse.failure(e))
            self.assertNotIn('private',pulse.failure(e))
            self.assertIn('premiumIndex',pulse.failure(e))
    def test_account_ten(self):
        api=pulse.API('paper')
        api.num=10
        def failed(m):raise urllib.error.URLError(TimeoutError())
        with self.assertLogs(level='ERROR') as log,ThreadPoolExecutor(1) as pool:
            self.assertFalse(pulse.batch(pool,[api],failed,'持仓检查'))
        line=log.output[0]
        for s in ['账户 10','模拟','持仓检查','超时']:self.assertIn(s,line)
    def test_multiple_ips(self):
        self.assertEqual(desktools.parse_ips('8.8.8.8  1.1.1.1，8.8.8.8\n'),['8.8.8.8','1.1.1.1'])
        for text in ('0.0.0.0','10.0.0.1','bad','8.8.8.8 127.0.0.1','224.0.0.1'):
            with self.assertRaises(ValueError):desktools.parse_ips(text)
    def test_paper_notice(self):
        api=pulse.API('paper')
        api.num=10
        channel=alerts.Channel()
        api.notice=channel.emit
        done=threading.Event()
        with patch.object(alerts,'post',side_effect=lambda *_:done.set()) as sender:
            channel.set(('https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=sampletest',''))
            channel.paper=False
            pulse.notify(api,'开仓')
            self.assertTrue(channel.pending.empty())
            channel.paper=True
            pulse.notify(api,'止盈平仓')
            self.assertTrue(done.wait(4))
            self.assertIn('【模拟】账户 10 · 止盈平仓',sender.call_args.args[1])
            channel.set(None)
