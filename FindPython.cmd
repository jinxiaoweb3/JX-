@echo off
set "PYCMD=py -3"
%PYCMD% -c "import sys,tkinter,ssl; assert sys.version_info>=(3,10)" >nul 2>&1
if not errorlevel 1 exit /b 0
set "PYCMD=python"
%PYCMD% -c "import sys,tkinter,ssl; assert sys.version_info>=(3,10)" >nul 2>&1
if not errorlevel 1 exit /b 0
echo 未找到带 Tk 的 Python 3.10 或更新版本。建议安装 Python 3.13 Windows 64 位完整版。
echo 安装时勾选 Add Python to PATH，保留 Tcl/Tk。安装后重新双击启动脚本。
echo 按 Y 打开 Python 官方下载页，按 N 退出。
choice /c YN /n
if errorlevel 2 exit /b 1
start "" "https://www.python.org/downloads/windows/"
exit /b 1
