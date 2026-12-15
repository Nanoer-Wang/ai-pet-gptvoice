@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
title 🐾 AI 宠物

echo 🐾 小宠正在苏醒…
echo.

REM 使用虚拟环境（如果有）
if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
)

python garden.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ⚠️  启动失败！
    echo 请先运行 install_deps.bat 配置环境
    pause
)
