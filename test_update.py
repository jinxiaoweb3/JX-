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
        with patch('urllib.request.urlopen',side_effect=[record('v3.3.0'),record('v3.15.0')]):
            self.assertIsNone(u.latest())
            self.assertEqual(u.latest()[0],'v3.15.0')
        with self.assertRaises(ValueError):u.version('v3.9.0/other')
    def test_hold(self):
        for mode in ['live','demo','paper']:
            f=self.base/(mode+'_test.json')
            f.write_text('{"pos":null,"additional":[{"q":"1"}]}')
        self.assertIn('实盘 1 笔',u.position_note(self.base))
        self.assertNotIn('Open positions',(Path(__file__).parent/'Start.bat').read_text(encoding='utf8'))
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,'w') as z:
            z.writestr(u.NAME+'.exe',b'test')
            z.writestr('version.txt','v3.9.1')
        raw.seek(0)
        raw.url='https://github.com/test'
        raw.headers={}
        with patch.object(u,'home',return_value=self.base),patch.object(u,'check_login'),patch('urllib.request.urlopen',return_value=raw),patch.object(u,'verify') as verify,patch('subprocess.run'):
            u.stage(self.base,'v3.9.1',lambda v:None)
            verify.assert_called_once()
        self.assertTrue((self.base/'JX-ready').is_dir())
        self.assertEqual(len(list(self.base.glob('*_test.json'))),3)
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
        with patch.object(u,'check_login'),patch.object(u,'home',return_value=self.base),patch('urllib.request.urlopen',return_value=raw),patch.object(u,'verify',side_effect=ValueError),patch.object(u,'unpack') as unpack:
            with self.assertRaises(ValueError):u.stage(self.base,'v3.5.0',lambda v:None)
            unpack.assert_not_called()
            self.assertFalse((self.base/'JX-ready').exists())

    def test_custom_cli(self):
        cli=self.base/'My Github'/'gh.exe'
        cli.parent.mkdir()
        cli.touch()
        entries=['.','relative',str(cli.parent),str(cli.parent)]
        with patch.dict(u.os.environ,ProgramFiles=str(self.base),PATH=u.os.pathsep.join(entries)):
            self.assertEqual(list(u.cli_candidates()),[cli])
            with patch('tkinter.messagebox.askyesno',return_value=True):
                self.assertEqual(u.select_cli(),cli)
            with patch('tkinter.messagebox.askyesno',return_value=False),patch('tkinter.filedialog.askopenfilename',return_value=''):
                self.assertIsNone(u.select_cli())
    def test_cli_login_failure(self):
        cli=self.base/'gh.exe'
        cli.touch()
        with patch.object(u,'home',return_value=self.base),patch('subprocess.run') as run,patch('urllib.request.urlopen') as download:
            run.return_value.returncode=1
            with self.assertRaisesRegex(ValueError,'auth login'):u.stage(self.base,'v3.5.2',lambda _:None,cli)
            download.assert_not_called()
    def test_same_cli(self):
        cli=self.base/'gh.exe'
        cli.touch()
        with patch('subprocess.run') as run:
            run.return_value.returncode=0
            u.check_login(cli)
            u.verify('archive','v3.5.2',cli)
            auth,verify=[c.args[0] for c in run.call_args_list]
            self.assertEqual(auth[:3],[str(cli),'auth','status'])
            self.assertEqual(verify[:3],[str(cli),'attestation','verify'])
            self.assertIn('refs/tags/v3.5.2',verify)
            self.assertIn('--deny-self-hosted-runners',verify)
