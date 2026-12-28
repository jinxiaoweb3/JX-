import unittest, tempfile, os, time
from unittest.mock import patch
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import quant, pulse, desktools, alerts

def children(w):
    for c in w.winfo_children():
        yield c
        yield from children(c)

class Update(unittest.TestCase):
    def test_capital(self):
        st=dict(start=51,balance=49,pos=None,losses=1,history=[1])
        pulse.paper_capital(st)
        pulse.paper_capital(st)
        self.assertEqual((st['start'],st['balance'],st['history']),(10001,9999,[1]))
        self.assertEqual(pulse.risk(st),0)
        self.assertEqual(pulse.LIMIT,10000)
    def test_ai(self):
        stats=(300,105,.61,.51,.2,.56)
        self.assertTrue(quant.confirms(stats,1))
        self.assertFalse(quant.confirms(stats,-1))
        self.assertTrue(quant.confirms(stats[:-1]+(.44,),-1))
        self.assertFalse(quant.confirms((300,105,.51,.51,.2,.9),1))
        self.assertFalse(quant.confirms(None,1))
        for mode in ('demo','live'):
            with self.assertRaises(pulse.Halt):pulse.run(mode,[None],cfg=pulse.Settings(ai=True))
    def test_screen(self):
        api=pulse.API('paper')
        scanner=pulse.Scanner(api)
        scanner.ai=True
        end=api.now()
        choices=[(dict(symbol='TESTUSDT',side=1),{})]*9
        with patch('pulse.ai_check',side_effect=[False,True,False,False,False]) as check:
            result=scanner.screen(end,choices)
            self.assertEqual(check.call_count,5)
            self.assertEqual(len(result),1)
            self.assertEqual(result[0][0]['ai_end'],end)
            self.assertNotIn('ai_end',choices[0][0])
            self.assertEqual(scanner.screen(end-60000,choices),[])
    def test_webhook_table(self):
        import sys,subprocess
        if __name__!='__main__':
            subprocess.run([sys.executable,__file__,'Update.test_webhook_table'],check=True,timeout=30)
            return
        root=tk.Tk()
        try:
            root.update()
            ui=SimpleNamespace(root=root,channel=alerts.Channel())
            w=desktools.hooks(ui)
            w.deiconify()
            root.update()
            table=next(x for x in children(w) if isinstance(x,ttk.Treeview))
            entry=next(x for x in children(w) if isinstance(x,ttk.Entry))
            entry.insert(0,'https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=example123456')
            next(x for x in children(w) if getattr(x,'title',None)=='添加到列表').invoke()
            until=time.monotonic()+5
            while time.monotonic()<until:
                root.update()
                if table.winfo_ismapped() and table.bbox('0'):break
                time.sleep(.02)
            self.assertTrue(table.winfo_ismapped(),(root.state(),w.state(),w.geometry()))
            self.assertTrue(table.bbox('0'),table.get_children())
            self.assertIn('123456',str(table.item('0')['values']))
            self.assertNotIn('example',str(table.item('0')['values']))
            self.assertEqual(str(table.master),str(table.pack_info()['in']))
        finally:root.destroy()
    def test_auto_balance(self):
        import sys,subprocess
        if __name__!='__main__':
            subprocess.run([sys.executable,__file__,'Update.test_auto_balance'],check=True,timeout=30)
            return
        import app
        with tempfile.TemporaryDirectory() as d,patch.object(app,'BASE',__import__('pathlib').Path(d)),patch.object(app.shortcut,'install'),patch('logging.basicConfig'),patch('logging.FileHandler'),patch.object(pulse,'read_balances',return_value=[(20,17)]) as call:
            root=tk.Tk()
            try:
                ui=app.App(root)
                ui.mode.set('币安测试网');ui.changed()
                w=desktools.api(ui,'demo')
                for e in children(w):
                    if isinstance(e,ttk.Entry) and e.cget('show'):e.insert(0,'dummy')
                next(x for x in children(w) if getattr(x,'title',None)=='添加到账户组').invoke()
                w.destroy()
                until=time.monotonic()+4
                while ui.querying and time.monotonic()<until:
                    root.update()
                    time.sleep(.01)
                call.assert_called_once()
                self.assertEqual(ui.metrics[0].get(),'20.0000')
                self.assertEqual(ui.metrics[1].get(),'17.0000')
                self.assertIsNone(ui.worker)
            finally:
                root.destroy()

if __name__=='__main__':unittest.main()
