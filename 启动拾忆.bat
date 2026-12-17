@echo off
chcp 65001 >nul
setlocal
title MemoryOS - Shiyi
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo [拾忆 · 错误] 未检测到 Python，请先安装 Python 3.12 或使用桌面安装包。
    pause
    exit /b 1
)

python "%~dp0launcher\run_server.py" --app-mode
if errorlevel 1 (
    echo.
    echo [拾忆] 启动遇到问题，可双击运行「环境检查与修复.bat」排查。
    pause
    exit /b 1
)
