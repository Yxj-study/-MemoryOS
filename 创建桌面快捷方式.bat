@echo off
chcp 65001 >nul
title 创建「拾忆」桌面快捷方式
cd /d "%~dp0"

python "%~dp0desktop\create_shortcut.py"
echo.
pause
