@echo off
chcp 65001 >nul
setlocal
title MemoryOS Check
cd /d "%~dp0"

python "%~dp0launcher\check_env.py"
echo.
pause
