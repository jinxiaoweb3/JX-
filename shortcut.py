"""Create the current user's shortcut only on normal Windows launches."""
import os,sys,logging
from pathlib import Path
import updater

def create(home,icon,test_desktop=None):
    import pythoncom
    from win32com.shell import shell,shellcon
    start=home/'Start.bat'
    if not start.is_file() or not icon.is_file():raise FileNotFoundError()
    pythoncom.CoInitialize()
    try:
        folder=test_desktop or Path(shell.SHGetFolderPath(0,shellcon.CSIDL_DESKTOPDIRECTORY,0,0))
        path=folder/(updater.NAME+'.lnk')
        def link():
            return pythoncom.CoCreateInstance(shell.CLSID_ShellLink,None,pythoncom.CLSCTX_INPROC_SERVER,shell.IID_IShellLink)
        def read():
            item=link()
            item.QueryInterface(pythoncom.IID_IPersistFile).Load(str(path))
            return item
        if path.exists() and read().GetDescription()!='JX Windows launcher':
            raise FileExistsError('Shortcut name already in use')
        item=link()
        item.SetPath(str(start))
        item.SetWorkingDirectory(str(home))
        item.SetDescription('JX Windows launcher')
        item.SetIconLocation(str(icon),0)
        item.SetShowCmd(7)
        item.QueryInterface(pythoncom.IID_IPersistFile).Save(str(path),1)
        check=read()
        if not start.samefile(check.GetPath(0)[0]) or not icon.samefile(check.GetIconLocation()[0]):
            raise ValueError('Shortcut verification failed')
    finally:
        pythoncom.CoUninitialize()

def install(base):
    if os.name!='nt' or not getattr(sys,'frozen',False):return
    try:
        home=updater.home()
        icon=Path(sys.executable).parent/'JX.ico'
        flag=base/'shortcut-version.txt'
        identity=updater.VERSION+' '+str(icon)
        if flag.exists() and flag.read_text(encoding='utf8')==identity:return
        create(home,icon)
        flag.write_text(identity,encoding='utf8')
        logging.info('桌面快捷方式已创建或更新')
    except Exception:
        logging.warning('无法创建快捷方式，请检查桌面权限或同名文件。仍可用 Start.bat 启动。')
