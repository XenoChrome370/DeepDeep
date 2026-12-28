@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "HERE=%~dp0"

set "DEEPDEEP_MODEL=%HERE%app\model"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "DEEPDEEP_ALLOW_DOWNLOAD=0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"

title DeepDeep - terminal chat
echo.
echo   DeepDeep terminal chat. Type /help for commands, /quit to exit.
echo.

"%HERE%app\python\python.exe" "%HERE%app\main.py"

echo.
pause
