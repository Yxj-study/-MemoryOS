@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
title MemoryOS - Shiyi
cd /d "%~dp0"

set "PY=D:\develop\anaconda\python.exe"
if not exist "%PY%" (
    for /f "delims=" %%I in ('where python 2^>nul') do (
        echo %%I | find /i "WindowsApps" >nul
        if errorlevel 1 (
            set "PY=%%I"
            goto :found_py
        )
    )
)
:found_py
if not exist "%PY%" (
    echo [拾忆 · 错误] 未检测到可用的 Python 环境，请使用 MemoryOS.exe 安装包。
    pause
    exit /b 1
)

if exist "%~dp0dist\MemoryOS\MemoryOS.exe" (
    start "" "%~dp0dist\MemoryOS\MemoryOS.exe"
    exit /b 0
)
"%PY%" "%~dp0launcher\run_server.py" --app-mode
if errorlevel 1 (
    echo.
    echo [拾忆] 启动遇到问题，可双击运行「环境检查与修复.bat」排查。
    pause
    exit /b 1
)
