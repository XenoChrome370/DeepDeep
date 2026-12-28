@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "HERE=%~dp0"

set "DEEPDEEP_MODEL=%HERE%app\model"
set "HF_HUB_OFFLINE=1"
set "TRANSFORMERS_OFFLINE=1"
set "DEEPDEEP_ALLOW_DOWNLOAD=0"
set "PYTHONUTF8=1"

title DeepDeep - setup check
echo Checking DeepDeep...
echo.
"%HERE%app\python\python.exe" -c "import sys, flask, torch, transformers; print('Portable Python:', sys.version.split()[0]); print('PyTorch:', torch.__version__); print('Transformers:', transformers.__version__)"
echo.
"%HERE%app\python\python.exe" "%HERE%app\main.py" --check
echo.
echo If everything above says OK / available, double-click START DeepDeep.bat.
pause
