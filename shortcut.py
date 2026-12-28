"""Create the current user's shortcut only on normal Windows launches."""
import os,sys,logging,subprocess
from pathlib import Path
import updater

SCRIPT=r"""
$ErrorActionPreference = 'Stop'
$folder = $env:JX_TEST_DESKTOP
if (!$folder) { $folder = [Environment]::GetFolderPath('DesktopDirectory') }
if (!$folder) { throw 'Desktop unavailable' }
$file = Join-Path $folder ($env:JX_TITLE + '.lnk')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($file)
if ((Test-Path -LiteralPath $file) -and $link.Description -ne 'JX Windows launcher') { throw 'Shortcut name already in use' }
$link.TargetPath = $env:JX_START
$link.WorkingDirectory = $env:JX_HOME
$link.Description = 'JX Windows launcher'
$link.IconLocation = $env:JX_ICON + ',0'
$link.WindowStyle = 7
$link.Save()
$check = $shell.CreateShortcut($file)
if ($check.TargetPath -ne $env:JX_START -or !$check.IconLocation.StartsWith($env:JX_ICON)) { throw 'Shortcut verification failed' }
"""
def create(home,icon,test_desktop=None):
    start=home/'Start.bat'
    if not start.is_file() or not icon.is_file():raise FileNotFoundError()
    env=dict(os.environ,JX_TITLE=updater.NAME,JX_HOME=str(home),JX_START=str(start),JX_ICON=str(icon),
             JX_TEST_DESKTOP=str(test_desktop or ''))
    pwsh=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([str(pwsh),'-NoProfile','-NonInteractive','-Command',SCRIPT],
                   check=True,env=env,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)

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
