@echo off
chcp 65001 >nul
title 停止 拾忆 · MemoryOS
cd /d "%~dp0"

python "%~dp0launcher\stop_server.py"
timeout /t 2 >nul
