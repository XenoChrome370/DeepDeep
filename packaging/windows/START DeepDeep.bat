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
set "DEEPDEEP_HOST=127.0.0.1"
set "DEEPDEEP_PORT=5000"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"

title DeepDeep - local AI
echo.
echo   DeepDeep - a private AI on this computer
echo   ----------------------------------------
echo   Starting the local server and opening your browser...
echo   Keep this window open while you chat. Close it to stop DeepDeep.
echo.

start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:%DEEPDEEP_PORT%/'" >nul 2>&1

"%HERE%app\python\python.exe" "%HERE%app\main.py" --gui

echo.
echo DeepDeep stopped. If an error appeared above, run CHECK setup.bat.
pause
