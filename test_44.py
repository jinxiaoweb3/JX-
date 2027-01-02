import unittest
from unittest.mock import patch
import pulse as p
import bulletin

class Release44(unittest.TestCase):
    def test_modes(self):
        st=dict(start=10000,balance=10000,day=p.today(),losses=0,cool=0,pos=None)
        cfg=p.Settings(day_limit=100)
        for n in range(1,13):
            p.settle(st,st['balance']-1)
            st['cool']=0
            self.assertEqual(p.ready(st,cfg,'live'),n<10)
            for mode in ('demo','paper'):
                self.assertTrue(p.ready(st,cfg,mode))
                self.assertTrue(p.ready(st,p.Settings(day_limit=1),mode))
        p.settle(st,st['balance']+1)
        self.assertTrue(p.streak_blocked(st,'live'))
        with patch('pulse.today',return_value='2099-10-03'):
            p.rollover(st)
            self.assertEqual(st['losses'],0)
            self.assertFalse(p.streak_blocked(st,'live'))
            self.assertEqual(st['start'],st['balance'])
    def test_break_streak(self):
        st=dict(start=100,balance=99,day=p.today(),losses=9)
        p.settle(st,100)
        self.assertFalse(p.streak_blocked(st,'live'))
        self.assertEqual(st['losses'],0)
    def test_notice(self):
        import tkinter as tk
        from types import SimpleNamespace
        root=tk.Tk()
        try:
            payload=dict(mine=0,likes=2,dislikes=1,more=False,comments=[dict(id=3,created=100000,body='test',mine=0)],total=1)
            with patch.object(bulletin.ui,'background',lambda w,b,fn,done:done(payload)):
                w=bulletin.show(SimpleNamespace(root=root))
                root.update_idletasks()
                self.assertIn('V5.0.2',w.title())
                editor=next(b for f in w.winfo_children() for b in f.winfo_children() if isinstance(b,tk.Text) and b.cget('state')=='normal')
                editor.insert('1.0','测试 👍')
                self.assertIn('测试',editor.get('1.0','end'))
                self.assertGreater(editor.winfo_reqheight(),20)
                self.assertTrue(any(getattr(b,'title',None)=='赞  2' for f in w.winfo_children() for b in f.winfo_children()))
        finally:root.destroy()
