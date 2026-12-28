import io, math, tempfile, time, unittest, urllib.error
from pathlib import Path
from unittest.mock import patch
import pulse,quant,quantui,quota

def data(n=300):
    rows=[]
    for i in range(n):
        x=10+math.sin(i*.3)+math.sin(i*.11)
        rows.append([i*60000,x,x+.3,x-.3,x+.1,2,i*60000+59999])
    return rows

class Research(unittest.TestCase):
    def test_cooldown(self):
        for code in (418,429):
            with tempfile.TemporaryDirectory() as tmp,patch.object(pulse,'ROOT',Path(tmp)):
                err=urllib.error.HTTPError('url',code,'',{'Retry-After':'65'},io.BytesIO(b'secret'))
                with patch('urllib.request.urlopen',side_effect=err) as send:
                    for _ in range(2):
                        with self.assertRaisesRegex(pulse.Halt,f'{code}.*time.*65') as ctx:
                            pulse.API('paper').call('time',token='secret')
                        self.assertNotIn('secret',str(ctx.exception))
                        quota.cache.clear()
                    self.assertEqual(send.call_count,1)
    def test_ban(self):
        with tempfile.TemporaryDirectory() as tmp,patch('quota.time.time',return_value=1700000000):
            err=urllib.error.HTTPError('url',418,'',{},io.BytesIO(b'IP banned until 1700000900000'))
            with self.assertRaisesRegex(pulse.Halt,'900 秒'):quota.check(Path(tmp),'host',pulse.Halt,err)
    def test_spacing(self):
        quota.observe('test',{'X-MBX-USED-WEIGHT-1M':'810'},dict(rateLimits=[dict(rateLimitType='REQUEST_WEIGHT',interval='MINUTE',intervalNum=1,limit=1000)]))
        self.assertGreater(quota.spacing('test'),quota.spacing('unused'))
    def test_research(self):
        with patch.object(pulse.API,'call',side_effect=[dict(serverTime=18000001),data(),data()]):
            out=quantui.research(('ATUSDT','UM','1m',False))
            for word in ['训练 160','验证 55','β +1.00','Brier','K ','ATR','CCI','MACD']:self.assertIn(word,out)
    def test_bad_bars(self):
        for i,val in [(0,9),(1,float('nan')),(3,20),(6,4)]:
            raw=data()
            raw[15][i]=val
            with self.assertRaises(ValueError):quant.parse(raw,18000000,60000)
        with self.assertRaises(ValueError):quant.parse([],0,60000)
    def test_flat(self):
        self.assertIn('暂停评分',quant.report([(1,1,1,1,0)]*250))
    def test_only_past(self):
        rows=quant.parse(data(),18000000,60000)
        with patch('quant.fit',wraps=quant.fit) as fit:
            quant.report(rows)
            first=fit.call_args_list[0].args
            quant.report(rows[:242]+[(1,2,.9,2,5)]*58)
            self.assertEqual(first,fit.call_args_list[2].args)
    def test_breakout(self):
        rows=[(1,1.1,.9,1,1)]*79+[(1,2,.9,2,2)]
        self.assertIn('放量突破',quant.features(rows)[1])
    def test_panel(self):
        import tkinter as tk
        from types import SimpleNamespace
        root=tk.Tk()
        try:
            chart=SimpleNamespace(request=lambda:('ATUSDT','UM','1m',False),ui=SimpleNamespace(root=root))
            with patch.object(quantui.ui,'background',lambda w,b,fn,done:done('分析完成')):
                quantui.open_panel(chart)
                root.update_idletasks()
                self.assertTrue(any('ATUSDT' in w.title() for w in root.winfo_children()))
        finally:root.destroy()
