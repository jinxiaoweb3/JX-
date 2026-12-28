import unittest,time,tempfile,urllib.error
from pathlib import Path
from unittest.mock import patch
import pulse as p

class PaperRecovery(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root=patch.object(p,'ROOT',Path(temp.name))
        root.start()
        self.addCleanup(root.stop)
        self.m=m=p.API('paper')
        m.file=p.ROOT/'paper_1.json'
        m.num=1
        m.st=dict(balance=50,start=50,losses=0,cool=0)
        p.store_positions(m.st,[dict(tag=s,symbol=s,d=1,lev=3,entry=10,q='1',sl='9',tp='11',phase='paper') for s in 'ABC'])
        m.session=p.Session()
    def test_remaining_after_close(self):
        m=self.m
        def quote(symbol):
            if symbol=='B':raise urllib.error.URLError(TimeoutError())
            return 10.5 if symbol=='A' else 11.5
        m.mark=quote
        for _ in range(2):m.session.commands.put((m.file,'A',time.monotonic()+15))
        p.commands(m.session,[m])
        self.assertFalse(p.pause_path('paper').exists())
        self.assertGreater(m.st['cool'],time.time())
        p.check(m)
        self.assertEqual([x['symbol'] for x in p.holdings(m.st)],['B'])
        self.assertEqual(m.quote_gaps,{'B'})
        self.assertEqual(len(m.st['history']),2)
        m.session.mark_cache.clear()
        m.mark=lambda s:10
        p.check(m)
        self.assertFalse(m.quote_gaps)
        self.assertFalse(p.ready(m.st,p.Settings(slots=5)))
    def test_missing_price(self):
        m=self.m
        m.mark=lambda _:(_ for _ in ()).throw(TimeoutError())
        m.session.commands.put((m.file,'A',time.monotonic()+10))
        p.commands(m.session,[m])
        self.assertEqual(len(p.holdings(m.st)),3)
        self.assertFalse(p.pause_path('paper').exists())
        self.assertNotEqual(p.pause_path('paper'),p.pause_path('live'))
    def test_still_blocks_rate_limit(self):
        m=self.m
        m.mark=lambda _:(_ for _ in ()).throw(p.Halt('限频'))
        with self.assertRaises(p.Halt):p.check(m)
