@echo off
cd /d "%~dp0"
echo ============================================
echo   观澜 · 网络内容安全分析系统（网页版）
echo   启动后自动打开 http://127.0.0.1:8000
echo ============================================
where python >nul 2>nul
if %errorlevel%==0 (
    python web_main.py
) else (
    py web_main.py
)
if %errorlevel% neq 0 (
    echo.
    echo 启动失败：请确认已安装 Python 3.10+ 并执行
    echo   pip install -r requirements.txt
)
pause
