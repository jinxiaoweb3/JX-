import unittest,os,tkinter as tk
from types import SimpleNamespace
from unittest.mock import Mock,patch
import strategies,pulse

class Filters(unittest.TestCase):
    def setUp(self):
        import app
        self.ui=u=app.App.__new__(app.App)
        u.ai=tk.BooleanVar(master=tk.Tcl(),value=False)
        u.study=SimpleNamespace(strict=True)
        u.worker=None
        u.installing=False
        u.rulebtn=Mock()
        u.rule=strategies.Rule()

    def test_disable_both(self):
        u=self.ui
        for original in (True,False):
            u.study.strict=True
            u.ai.set(original)
            self.assertTrue(u.ai_enabled())
            self.assertTrue(u.apply_strategy(u.rule,False))
            self.assertFalse(u.study.strict)
            self.assertFalse(u.ai_enabled())
            rows=[({'symbol':'BTCUSDT','side':1},{})]
            scanner=SimpleNamespace(session=SimpleNamespace(study=u.study),ai=u.ai_enabled())
            self.assertIs(pulse.Scanner.screen(scanner,0,rows),rows)
            u.apply_strategy(u.rule,True)
            self.assertFalse(u.study.strict)
            self.assertTrue(u.ai_enabled())

    def test_temporary_ai_not_saved(self):
        u=self.ui
        for original in (True,False):
            u.study.strict=True
            u.ai.set(original)
            u.apply_strategy(u.rule,True)
            self.assertTrue(u.ai_enabled())
            self.assertEqual(u.ai.get(),original)
            u.study.strict=False
            self.assertEqual(u.ai_enabled(),original)

    def test_running_locked(self):
        u=self.ui
        u.worker=object()
        self.assertFalse(u.apply_strategy(u.rule,False))
        self.assertTrue(u.study.strict)
        self.assertTrue(u.ai_enabled())

    def test_strict_blocks_other_modes(self):
        import app
        u=self.ui
        u.querying=False
        u.config=lambda:SimpleNamespace(ai=u.ai_enabled())
        for mode in ('真实交易','币安测试网'):
            u.mode=SimpleNamespace(get=lambda:mode)
            with patch.object(app.messagebox,'showerror') as error:
                u.start()
                self.assertEqual(error.call_args.args[0],'严格确认')
                self.assertIsNone(u.worker)
