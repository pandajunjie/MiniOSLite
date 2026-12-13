@echo off
chcp 65001 >nul
set "ROOT=%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    echo 未找到 pythonw。请先安装 Python 3.10 或更高版本，或直接运行 dist\MiniOSLite.exe。
    pause
    exit /b 1
)
start "" pythonw "%ROOT%src\exe_main.py"
