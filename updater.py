"""JX 自动交易机器人 · updates use public GitHub releases, never trading credentials."""
from pathlib import Path
import os,sys,json,re,urllib.request,urllib.error,urllib.parse,subprocess,zipfile,tempfile,shutil,threading
NAME='JX 自动交易机器人'
VERSION='3.10.0'
REPO='jinxiaoweb3/JX-'
API='https://api.github.com/repos/'+REPO
TAG=re.compile(r'v([0-9]{1,5})\.([0-9]{1,5})\.([0-9]{1,5})')
LIMIT=125*1024*1024

def version(tag):
    match=TAG.fullmatch(tag)
    if not match:raise ValueError('版本标签应为 v主版本.次版本.修订号')
    return tuple(map(int,match.groups()))

def latest():
    req=urllib.request.Request(API+'/releases/latest',headers={'User-Agent':'JX-Desktop/'+VERSION})
    try:
        with urllib.request.urlopen(req,timeout=10) as r: data=json.loads(r.read(1024*1024))
    except urllib.error.HTTPError as exc:
        if exc.code==404:return None
        raise
    tag=data['tag_name']
    if data.get('draft') or data.get('prerelease') or version(tag)<=version('v'+VERSION):return None
    if not any(a['name']=='JX-Windows.zip' for a in data.get('assets',[])):raise ValueError('新版本缺少 JX-Windows.zip')
    return tag,(data.get('body') or '无版本说明')[:800]

def position_note(base):
    # This summary is informational only. Missing or unreadable data must not block updates.
    lines=[]
    for prefix,name in [('paper','本地模拟'),('demo','测试网'),('live','实盘')]:
        try:
            n=0
            for file in base.glob(prefix+'*.json'):
                state=json.loads(file.read_text(encoding='utf8'))
                n+=int(bool(state.get('pos')))+len(state.get('additional') or [])
            if n:lines.append(f'{name} {n} 笔')
        except (ValueError,TypeError,AttributeError,OSError):lines.append(name+' 状态未知')
    return ('本地持仓记录（非交易所实时查询） · '+'，'.join(lines)+'\n' if lines else '')+(
        '更新不会自动平仓、撤单或删除记录。重启期间机器人不管理持仓，模拟止盈止损也会中断。'
        '请在币安 App 或对应测试网核对仓位、挂单和保护单。升级后需手动启动机器人。')

def cli_candidates():
    # Only explicit local paths. Never look up a bare command in the current directory.
    dirs=[os.environ.get('ProgramFiles','C:/Program Files')+'/GitHub CLI']
    dirs.extend(os.environ.get('PATH','').split(os.pathsep))
    seen=set()
    for entry in dirs:
        folder=Path(entry.strip('"'))
        if not folder.is_absolute() or str(folder).startswith('\\\\'):continue
        exe=folder/'gh.exe'
        if exe in seen:continue
        seen.add(exe)
        if exe.is_file():yield exe

def fingerprint(exe):
    import hashlib
    digest=hashlib.sha256()
    with exe.open('rb') as f:
        for chunk in iter(lambda:f.read(262144),b''):digest.update(chunk)
    return digest.hexdigest()

def remembered_cli(base):
    try:
        v=json.loads((base/'github-cli.json').read_text(encoding='utf8'))
        exe=Path(v['path'])
        if (exe.is_absolute() and not str(exe).startswith(chr(92)*2) and exe.name.lower()=='gh.exe'
            and exe.is_file() and fingerprint(exe)==v['digest']):return exe
    except (OSError,KeyError,ValueError,TypeError):pass

def select_cli():
    from tkinter import messagebox,filedialog
    for exe in cli_candidates():
        if messagebox.askyesno(NAME,'请核对 GitHub CLI 路径，只允许使用你安装的程序。\n\n'+str(exe)+'\n\n使用此文件检查登录并验证更新？选择“否”可继续查找。'):
            return exe
    selected=filedialog.askopenfilename(title='选择已安装的 GitHub CLI（gh.exe）',filetypes=[('GitHub CLI','gh.exe')])
    if not selected:return None
    exe=Path(selected)
    if exe.name.lower()!='gh.exe' or not exe.is_absolute() or str(exe).startswith('\\\\') or not exe.is_file():
        messagebox.showwarning(NAME,'请选择本机安装的 gh.exe。')
        return None
    return exe

def check_login(cli):
    if not cli or not cli.is_file():raise ValueError('找不到 GitHub CLI，请重新选择 gh.exe。')
    result=subprocess.run([str(cli),'auth','status','--hostname','github.com','--active'],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
        timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise ValueError('无法确认 GitHub 登录，请检查网络。若未登录，在 PowerShell 运行：\n& "'+str(cli)+'" auth login --hostname github.com --web')

def verify(path,tag,cli):
    version(tag)
    result=subprocess.run([str(cli),'attestation','verify',str(path),'--repo',REPO,
        '--signer-workflow',REPO+'/.github/workflows/jx-release.yml','--source-ref','refs/tags/'+tag,
        '--deny-self-hosted-runners'],capture_output=True,timeout=90,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:raise ValueError('GitHub 来源签名验证失败，请核实登录状态和发布工作流。')

def unpack(path,out,tag):
    with zipfile.ZipFile(path) as z:
        seen=set()
        if sum(a.file_size for a in z.infolist())>350*1024**2:raise ValueError('更新包过大')
        for a in z.infolist():
            parts=a.filename.rstrip('/').split('/')
            if any(not x or x in ('.','..') or x[-1] in ' .' or re.search(r'[\\:\x00-\x1f]',x) for x in parts):raise ValueError('不安全的文件路径')
            if a.filename.casefold() in seen or a.external_attr>>28==10:raise ValueError('重复路径或链接')
            seen.add(a.filename.casefold())
        z.extractall(out)
    if not (out/(NAME+'.exe')).is_file() or (out/'version.txt').read_text(encoding='utf-8-sig').strip()!=tag:raise ValueError('版本不匹配')

def home():
    root=Path(sys.executable if getattr(sys,'frozen',False) else __file__).resolve().parent
    if root.name=='JX-current':return root.parent
    if root.name==NAME and root.parent.name=='dist':return root.parent.parent
    return root

def refresh_launcher(root,out):
    # A pre-3.9 root launcher can survive many JX-current upgrades.
    import hashlib
    old=root/'Start.bat'
    if not old.is_file() or old.is_symlink():return
    if hashlib.sha256(old.read_bytes().replace(b'\r\n',b'\n')).hexdigest()!='1f305f683838855c10f9876df44a1944879cde73eeda7f0ddf4bb8d1c4692a3d':return
    replacement=out/'Start.bat'
    if not replacement.is_file():raise ValueError('更新包缺少启动器')
    temp=out.parent/'launcher.tmp'
    shutil.copyfile(replacement,temp)
    temp.replace(old)

def stage(base,tag,notify,cli=None):
    version(tag)
    root=home()
    target=root/'JX-ready'
    if target.exists():raise ValueError('有更新等待安装，请使用 Start.bat 重新启动')
    notify('检查登录')
    check_login(cli)
    if cli:
        try:(base/'github-cli.json').write_text(json.dumps(dict(path=str(cli),digest=fingerprint(cli))),encoding='utf8')
        except OSError:pass
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        path=Path(tmp)/'JX-Windows.zip'
        url='https://github.com/'+REPO+'/releases/download/'+tag+'/JX-Windows.zip'
        with urllib.request.urlopen(url,timeout=25) as src,path.open('wb') as dst:
            u=urllib.parse.urlsplit(src.url)
            if u.scheme!='https' or not (u.hostname=='github.com' or u.hostname.endswith('.githubusercontent.com')):raise ValueError('下载来源无效')
            size=int(src.headers.get('Content-Length') or 0)
            while chunk:=src.read(256*1024):
                if dst.tell()+len(chunk)>LIMIT:raise ValueError('更新包过大')
                dst.write(chunk)
                notify('下载中 %d%%'%(100*dst.tell()/size) if size else '下载中 %.1f MB'%(dst.tell()/1048576))
        notify('正在校验签名')
        verify(path,tag,cli)
        out=Path(tmp)/'new'
        unpack(path,out,tag)
        notify('正在自检')
        subprocess.run([str(out/(NAME+'.exe')),'--jx-check'],timeout=45,check=True,cwd=out)
        refresh_launcher(root,out)
        out.rename(target)

def install_ui(app,button):
    from tkinter import messagebox
    busy=[False]
    import queue
    results=queue.Queue()
    def work(fn):
        try:results.put(('ok',fn()))
        except Exception as exc:results.put(('error',str(exc) if isinstance(exc,ValueError) else type(exc).__name__))
    def check(auto=False):
        if busy[0] or app.closing:return
        busy[0]=True
        button.config(text='检查中',state='disabled')
        threading.Thread(target=work,args=(latest,),daemon=True).start()
        poll(auto,False)
    def poll(auto,install):
        if results.empty():
            app.root.after(200,lambda:poll(auto,install))
            return
        kind,payload=results.get()
        if kind=='progress':
            button.config(text=payload)
            app.root.after(50,lambda:poll(auto,install))
            return
        busy[0]=False
        button.config(text='检查更新',state='normal')
        if install:
            app.installing=False
            app.startbtn.config(state='normal')
        if kind=='error':
            if not auto:messagebox.showwarning(NAME,'更新未完成，原版本保留。'+payload)
            return
        if install:
            messagebox.showinfo(NAME,'签名及自检通过。请关闭程序，再双击原目录 Start.bat 完成升级。')
            return
        if not payload:
            if not auto:messagebox.showinfo(NAME,'当前版本 '+VERSION+'，未发现更高的正式发布版本。')
            return
        tag,notes=payload
        button.config(text='新版 '+tag)
        if app.worker or app.querying or app.closing:
            if not auto and not app.closing:messagebox.showinfo(NAME,position_note(app.pausefile.parent)+'\n请先停止运行并等待查询结束，再点检查更新。有仓也可升级。')
            return
        if not messagebox.askyesno('发现新版本 '+tag,notes+'\n\n'+position_note(app.pausefile.parent)+'\n\n下载并验证新版？'):return
        if app.worker or app.querying or app.closing:return
        cli=remembered_cli(app.pausefile.parent) or select_cli()
        if not cli or app.worker or app.querying or app.closing:return
        app.installing=busy[0]=True
        app.startbtn.config(state='disabled')
        button.config(text='准备下载',state='disabled')
        threading.Thread(target=work,args=(lambda:stage(app.pausefile.parent,tag,lambda msg:results.put(('progress',msg)),cli),),daemon=True).start()
        poll(False,True)
    button.cmd=check
    app.root.after(2500,lambda:check(True))
