@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
title Create Shiyi Shortcut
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

"%PY%" "%~dp0desktop\create_shortcut.py"
echo.
pause
