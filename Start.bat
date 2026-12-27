@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
if exist "JX-ready" (
 powershell.exe -NoProfile -NonInteractive -Command "& { $ErrorActionPreference='Stop'; $p=Join-Path $env:LOCALAPPDATA 'Pulse50Group'; if(Test-Path $p){$lock=[IO.File]::Open((Join-Path $p 'window.lock'),'OpenOrCreate','ReadWrite','None'); Get-ChildItem -Path $p -Filter '*.json' | Where-Object {$_.Name -match '^(live|demo|paper)'} | ForEach-Object { $state=Get-Content -Raw -Encoding UTF8 $_.FullName | ConvertFrom-Json; if($state.pos -or $state.additional){throw 'Open positions'} }}; $old='JX-backup-'+(Get-Date -Format yyyyMMddHHmmss); if(Test-Path JX-current){Rename-Item JX-current $old}; try { Rename-Item JX-ready JX-current; $proc=Start-Process -FilePath '.\JX-current\JX 自动交易机器人.exe' -ArgumentList '--jx-check' -Wait -PassThru; if($proc.ExitCode -ne 0){throw 'Startup test failed'} } catch { if(Test-Path JX-current){Rename-Item JX-current ('JX-failed-'+$old)}; if(Test-Path $old){Rename-Item $old JX-current}; throw } }"
 if errorlevel 1 echo 更新未完成，请检查是否已关闭程序及所有仓位。继续加载原版本。
)
if exist "JX-current\JX 自动交易机器人.exe" (
 start "" "JX-current\JX 自动交易机器人.exe"
 exit /b
)
if exist "dist\JX 自动交易机器人\JX 自动交易机器人.exe" (
 start "" "dist\JX 自动交易机器人\JX 自动交易机器人.exe"
 exit /b
)
if exist "JX 自动交易机器人.exe" (
 start "" "JX 自动交易机器人.exe"
 exit /b
)
call FindPython.cmd
if errorlevel 1 exit /b 1
%PYCMD% -c "import sys,subprocess,pathlib; w=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(w),'app.py'],creationflags=0x08000000)"
if errorlevel 1 (
 echo 窗口启动失败，尝试显示错误信息
 %PYCMD% app.py
 pause
)
