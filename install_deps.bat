@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
title 🐾 AI 宠物 — 安装依赖

echo =============================================
echo   🐾 AI 宠物 - 环境配置工具
echo =============================================
echo.
echo 本工具将配置运行所需的环境
echo.

REM ---------- 检查 Python ----------
echo [1/3] 检测 Python…
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ❌ 未找到 Python！
    echo    请先安装 Python 3.10 或更高版本
    echo    下载地址: https://www.python.org/downloads/
    echo.
    echo    安装时请勾选 "Add Python to PATH"
    pause
    exit /b 1
)
python --version

REM ---------- 检查/创建虚拟环境 ----------
echo.
echo [2/3] 配置虚拟环境…
if not exist "venv\" (
    echo 创建虚拟环境…
    python -m venv venv || exit /b 1
)
call venv\Scripts\activate.bat || exit /b 1

REM ---------- 安装依赖 ----------
echo.
echo [3/3] 安装依赖…
python -m pip install -r requirements.txt || exit /b 1
python -m pip install pyinstaller || exit /b 1

echo.
echo ✅ 环境配置完成！
echo.
echo 启动方式:
echo   run.bat         - 直接运行宠物
echo   build_exe.bat   - 打包成 .exe
echo.
pause
