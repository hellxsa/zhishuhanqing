@echo off
chcp 65001 > nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境，请先执行：
    echo     python -m venv .venv
    echo     .venv\Scripts\python.exe scripts\offline_install.py akshare duckdb fastapi uvicorn
    pause
    exit /b 1
)

if not exist "frontend\dist\index.html" (
    echo [提示] 未找到前端构建产物，正在构建...
    pushd frontend
    call npm install
    call npm run build
    popd
)

echo 启动 A股研究终端 ...
start "" http://127.0.0.1:5555/
.venv\Scripts\python.exe backend\main.py
pause
