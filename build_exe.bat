@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
if exist venv\Scripts\activate.bat call venv\Scripts\activate.bat
title 🐾 AI 宠物 — 打包工具

echo =============================================
echo   🐾 AI 宠物 Windows 打包工具
echo =============================================
echo.
echo 本工具将把 AI 宠物打包成单个 .exe 文件
echo 你可以在任何 Windows 电脑上直接运行
echo.
pause

echo.
echo [1/3] 检测 Python…
where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo ❌ 未找到 Python！请先安装 Python 3.10+
    echo    下载: https://www.python.org/downloads/
    pause
    exit /b 1
)
python --version

echo.
echo [2/3] 安装所需依赖…
python -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    exit /b 1
)

echo.
echo [3/3] 安装 PyInstaller…
python -m pip install pyinstaller
if %ERRORLEVEL% NEQ 0 (
    echo ❌ PyInstaller 安装失败
    pause
    exit /b 1
)

echo.
echo =============================================
echo  开始打包，这可能需要几分钟…
echo =============================================
echo.

pyinstaller ai-pet.spec --clean --noconfirm

if %ERRORLEVEL% EQU 0 (
    echo.
    echo ✅ 打包成功！
    echo.
    echo 输出文件: dist\AI宠物.exe
    echo.
    echo 你可以把整个 dist\ 文件夹发给别人
    echo 双击 AI宠物.exe 即可运行
    echo.
    echo 提示：首次运行会弹出配置窗口，填入 API Key 即可
) else (
    echo.
    echo ❌ 打包失败，请检查上面的错误信息
)

pause
