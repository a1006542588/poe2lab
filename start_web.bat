@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境 .venv，请先运行: python -m venv .venv ^&^& .\.venv\Scripts\pip install -r requirements.txt
    pause
    exit /b 1
)
echo ============================================================
echo   PoE2 Foundry 公网多人版 - 本地测试启动
echo   工作台地址:   http://127.0.0.1:8765/
echo   站长后台地址: http://127.0.0.1:8765/admin
echo   默认管理员:   admin / admin123456 (可在 .env 修改)
echo ============================================================
".venv\Scripts\python.exe" -m server.main
pause
