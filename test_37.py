import unittest,tempfile,json,threading
from unittest.mock import patch
from pathlib import Path
import alerts,pulse,updater

class Events(unittest.TestCase):
    def test_no_network_by_default(self):
        c=alerts.Channel()
        c.emit('test')
        self.assertTrue(c.pending.empty())
        self.assertIsNone(c.thread)
    def test_official_destinations(self):
        wx='https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=sampletest'
        dd='https://oapi.dingtalk.com/robot/send?access_token=sampletest'
        for bad in [wx+'&other=1',wx.replace('https:','http:'),dd.replace('.com','.com.other'),dd+'#bad']:
            with self.assertRaises(ValueError):alerts.target(bad)
        with self.assertRaises(ValueError):alerts.target(wx,'bad')
        self.assertIn('&timestamp=123&sign=',alerts.target(dd,'dummy',123))
        with patch.object(alerts,'request',return_value=b'{"errcode":0}') as mock:
            alerts.post((wx,''),'test')
            req=mock.call_args.args[0]
            self.assertEqual(req.full_url,wx)
            self.assertIn('test',json.loads(req.data)['text']['content'])
        with patch.object(alerts,'request',return_value=b'{"errcode":1}'):
            with self.assertRaises(ValueError):alerts.post((dd,''),'test')
    def test_public_ip(self):
        with patch.object(alerts,'request',return_value=b'192.168.0.5'):
            with self.assertRaises(ValueError):alerts.public_ip()
    def test_notices(self):
        m=pulse.API('paper')
        m.num=1
        m.st=dict(balance=50,pos=None,start=50,cool=0,losses=0)
        notes=[]
        m.notice=notes.append
        m.key='private'
        with tempfile.TemporaryDirectory() as d:
            m.file=Path(d)/'test.json'
            p=dict(symbol='ABCUSDT',tag='1',d=1,entry=10,q='1',sl='9',tp='11',margin='ISOLATED',lev=2)
            pulse.send(m,p)
            pulse.paper_close(m,p,11,'止盈')
        self.assertEqual(len(notes),2)
        self.assertIn('开仓',notes[0])
        self.assertIn('止盈平仓',notes[1])
        self.assertNotIn('private',str(notes))
    def test_cli_changed(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            f=base/'gh.exe'
            f.write_bytes(b'original')
            (base/'github-cli.json').write_text(json.dumps(dict(path=str(f),digest=updater.fingerprint(f))))
            self.assertEqual(updater.remembered_cli(base),f)
            f.write_bytes(b'other')
            self.assertIsNone(updater.remembered_cli(base))

class Early(unittest.TestCase):
    def test_limits(self):
        api=pulse.API('paper')
        s=pulse.Scanner(api)
        api.now=lambda:65000
        picks=[({'score':1},{}),({'score':2},{})]
        self.assertFalse(s.publish_early(60000,31,31,picks))
        self.assertFalse(s.publish_early(60000,32,28,picks))
        self.assertFalse(s.publish_early(60000,32,32,[]))
        self.assertFalse(s.publish_early(0,32,32,picks))
        self.assertTrue(s.publish_early(60000,32,29,picks))
        self.assertEqual(s.result[1][0][0]['score'],2)
    def test_inflight(self):
        api=pulse.API('paper')
        api.now=lambda:65000
        symbols=[dict(symbol=str(i),quoteAsset='USDT',marginAsset='USDT',status='TRADING',contractType='PERPETUAL') for i in range(40)]
        api.call=lambda path,coin=False:[] if 'ticker' in path else dict(symbols=[] if coin else symbols)
        s=pulse.Scanner(api)
        s.early=True
        gate=threading.Event()
        def inspect(job):
            if int(job[1])>=32:gate.wait(4)
            return dict(eligible=True,status='ok',side=1,score=int(job[1]))
        s.inspect=inspect
        with tempfile.TemporaryDirectory() as d,patch.object(pulse,'ROOT',Path(d)):
            thread=threading.Thread(target=s.cycle,args=(60000,))
            thread.start()
            try:
                self.assertTrue(s.wake.wait(3))
                self.assertTrue(thread.is_alive())
                self.assertEqual(len(s.result[1]),32)
            finally:
                gate.set()
                thread.join()
            self.assertEqual(len(s.result[1]),32)
            self.assertTrue((Path(d)/'paper_scan.csv').exists())
