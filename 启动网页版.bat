@echo off
cd /d "%~dp0"
echo ============================================
echo   观澜·网络内容安全分析系统（网页版）
echo   启动后自动打开 http://127.0.0.1:8000
echo ============================================
set "PY="
py -3 -c "import flask" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto run
python -c "import flask" >nul 2>nul
if not errorlevel 1 set "PY=python"
:run
if not defined PY goto nodeps
%PY% web_main.py
if %errorlevel% neq 0 goto failed
exit /b 0
:failed
echo.
echo 启动失败：请在本目录执行 %PY% -m pip install -r requirements.txt 后重试。
pause
exit /b 1
:nodeps
echo.
echo 启动失败：未检测到已安装 Flask 的 Python 3.10+ 环境。
echo 请先在本目录执行：
echo   py -3 -m pip install -r requirements.txt
echo 或
echo   python -m pip install -r requirements.txt
pause
exit /b 1
