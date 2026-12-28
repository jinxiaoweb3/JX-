import unittest
from unittest.mock import patch,MagicMock
import io,threading,tempfile
from pathlib import Path
import desktopnet,pulse,bulletin

class Desktop461(unittest.TestCase):
    def test_direct(self):
        with patch.object(desktopnet,'_local',threading.local()),patch('urllib.request.getproxies',return_value={}),patch('http.client.HTTPSConnection') as cls:
            resp=cls.return_value.getresponse.return_value
            resp.status=200
            resp.will_close=False
            resp.read.return_value=b'{"serverTime":123}'
            for _ in range(2):
                with desktopnet.reuse('https://fapi.binance.com/fapi/v1/time',pulse.TLS) as f:
                    self.assertIn(b'123',f.read())
            self.assertEqual(cls.call_count,1)
            with self.assertRaises(ValueError):desktopnet.reuse('https://example.org/time',pulse.TLS)

    def test_private_not_reused(self):
        with patch.object(desktopnet,'enabled',True),patch('desktopnet.reuse') as reuse,patch('urllib.request.build_opener') as opener,patch('quota.check'),patch('quota.observe'):
            opener.return_value.open.return_value.__enter__.side_effect=lambda:io.BytesIO(b'{}')
            client=pulse.API('demo',('mock',b'fake'))
            client.auth('time')
            client.auth('order','POST')
            reuse.assert_not_called()
            self.assertEqual(opener.return_value.open.call_count,2)

    def test_probe(self):
        with patch('urllib.request.build_opener') as op,patch('quota.check'):
            op.return_value.open.return_value.__enter__.side_effect=lambda:io.BytesIO(b'{"serverTime":1}')
            result=desktopnet.probe()
            self.assertEqual(result.count('可达'),3)
            for call in op.return_value.open.call_args_list:
                self.assertTrue(call.args[0].endswith('/v1/time'))

    def test_scope(self):
        import tkinter as tk
        from types import SimpleNamespace
        root=tk.Tk()
        try:
            def sync(w,b,fn,callback):callback(fn())
            app=SimpleNamespace(root=root)
            with patch.object(bulletin.ui,'background',sync),patch.object(bulletin,'request') as req,patch('webbrowser.open') as browser:
                payload=dict(badge='JX-demo',admin=False,body='Desktop',mine=0,likes=1,dislikes=0,total=0,comments=[],more=False,version='4.6.0')
                req.return_value=payload
                def editor(w):
                    return next(b for f in w.winfo_children() for b in f.winfo_children() if getattr(b,'title',None)=='撰写公告')
                w=bulletin.show(app)
                self.assertFalse(editor(w).winfo_manager())
                w.destroy()
                req.return_value=dict(payload,admin=True)
                w=bulletin.show(app)
                self.assertEqual(editor(w).winfo_manager(),'pack')
                editor(w).invoke()
                dlg=next(child for child in w.winfo_children() if isinstance(child,tk.Toplevel))
                text=next(child for f in dlg.winfo_children() for child in f.winfo_children() if isinstance(child,tk.Text))
                text.insert('1.0','桌面测试 🚀')
                publish=next(b for f in dlg.winfo_children() for b in f.winfo_children() if getattr(b,'title',None)=='确认发布')
                req.side_effect=[{'ok':True},payload]
                with patch.object(bulletin.ui.messagebox,'askyesno',return_value=True):publish.invoke()
                self.assertEqual(req.call_args_list[-2].args[0],'notice')
                self.assertIn('桌面测试',req.call_args_list[-2].args[1]['body'])
                browser.assert_not_called()
        finally:root.destroy()

    def test_image(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'img.png'
            Image.new('RGB',(1600,1000),'blue').save(path)
            data=bulletin.encode_picture(path)
            self.assertTrue(data.startswith('data:image/jpeg;base64,'))
            self.assertLessEqual(len(data),320000)
