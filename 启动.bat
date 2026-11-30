@echo off
cd /d "%~dp0"
echo ============================================
echo   网络信息内容安全分析系统
echo ============================================
where python >nul 2>nul
if %errorlevel%==0 (
    python main.py
) else (
    py main.py
)
if %errorlevel% neq 0 (
    echo.
    echo 启动失败：请确认已安装 Python 3.10+ 并执行
    echo   pip install -r requirements.txt
)
pause
