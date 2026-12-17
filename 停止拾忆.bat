@echo off
chcp 65001 >nul
setlocal
title Stop MemoryOS
cd /d "%~dp0"

python "%~dp0launcher\stop_server.py"
timeout /t 2 >nul
