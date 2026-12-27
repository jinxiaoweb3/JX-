import io,json,unittest,zipfile,tempfile
from pathlib import Path
from unittest.mock import patch
import updater as u

class Updates(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.base=Path(d.name)
    def test_new(self):
        def record(tag):return io.BytesIO(json.dumps(dict(tag_name=tag,assets=[dict(name='JX-Windows.zip')])).encode())
        with patch('urllib.request.urlopen',side_effect=[record('v3.3.0'),record('v3.10.0')]):
            self.assertIsNone(u.latest())
            self.assertEqual(u.latest()[0],'v3.10.0')
        with self.assertRaises(ValueError):u.version('v3.9.0/other')
    def test_hold(self):
        for mode in ['live','demo','paper']:
            f=self.base/(mode+'_test.json')
            f.write_text('{"pos":null,"additional":[{"q":"1"}]}')
            with self.assertRaises(ValueError):u.stage(self.base,'v3.5.0',print)
            f.unlink()
    def test_unpack(self):
        file=self.base/'download.zip'
        with zipfile.ZipFile(file,'w') as z:
            z.writestr(u.NAME+'.exe',b'test')
            z.writestr('version.txt','v3.5.0')
        u.unpack(file,self.base/'new','v3.5.0')
        with self.assertRaises(ValueError):u.unpack(file,self.base/'bad','v3.6.0')
        with zipfile.ZipFile(file,'a') as z:z.writestr('../escape','x')
        with self.assertRaises(ValueError):u.unpack(file,self.base/'unsafe','v3.5.0')
        self.assertFalse((self.base/'escape').exists())
    def test_no_signature(self):
        raw=io.BytesIO(b'invalid')
        raw.url='https://github.com/test'
        raw.headers={}
        with patch.object(u,'home',return_value=self.base),patch('urllib.request.urlopen',return_value=raw),patch.object(u,'verify',side_effect=ValueError),patch.object(u,'unpack') as unpack:
            with self.assertRaises(ValueError):u.stage(self.base,'v3.5.0',lambda v:None)
            unpack.assert_not_called()
            self.assertFalse((self.base/'JX-ready').exists())
