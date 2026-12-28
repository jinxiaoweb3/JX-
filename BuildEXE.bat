@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set PYTHONUTF8=1
call FindPython.cmd
if errorlevel 1 exit /b 1
echo 将使用独立构建环境从 PyPI 安装 PyInstaller 并创建 Windows 程序。
echo 同名 dist\JX 自动交易机器人 构建目录将被替换，交易数据保存在用户目录。
choice /c YN /m "Continue?"
if errorlevel 2 exit /b
%PYCMD% -m venv .buildenv || goto fail
".buildenv\Scripts\python.exe" -m pip install --index-url https://pypi.org/simple "pyinstaller>=6.14,<7" "websockets==15.0.1" "pywin32>=310,<400" "Pillow>=12,<14" || goto fail
".buildenv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --hidden-import win32com.shell.shell --hidden-import win32crypt --icon JX.ico --onedir --name "JX 自动交易机器人" app.py || goto fail
if not exist "dist\JX 自动交易机器人\JX 自动交易机器人.exe" goto fail
copy /Y "JX.ico" "dist\JX 自动交易机器人\JX.ico" || goto fail
echo 构建成功。请保留整个 JX 自动交易机器人 文件夹，双击其中的 JX 自动交易机器人.exe。
start "" explorer.exe "%CD%\dist\JX 自动交易机器人"
pause
exit /b
:fail
echo 构建失败，请查看上方报错。仍可使用 Start.bat。
pause
exit /b 1
