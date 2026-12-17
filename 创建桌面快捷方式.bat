@echo off
chcp 65001 >nul
setlocal
title Create Shiyi Shortcut
cd /d "%~dp0"

python "%~dp0desktop\create_shortcut.py"
echo.
pause
