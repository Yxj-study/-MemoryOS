@echo off
chcp 65001 >nul
title 拾忆 · 环境检查与修复
cd /d "%~dp0"

python "%~dp0launcher\check_env.py"
echo.
pause
