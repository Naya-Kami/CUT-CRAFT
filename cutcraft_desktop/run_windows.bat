@echo off
setlocal
set PYTHONUTF8=1
cd /d "%~dp0"

echo ==================================================
echo   CutCraft Pro Launcher for Windows
echo ==================================================
echo.

set "PYCMD="
py -3 -c "import sys" >nul 2>nul
if not errorlevel 1 set "PYCMD=py -3"

if "%PYCMD%"=="" (
    python -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PYCMD=python"
)

if "%PYCMD%"=="" (
    echo [ERROR] Python 3 was not found on this PC.
    echo Please install Python 3.10+ from https://www.python.org/downloads/
    echo Make sure to check "Add python.exe to PATH" during installation.
    echo.
    pause
    exit /b 1
)

if exist ".venv\Scripts\python.exe" goto CHECK_VENV

echo [1/2] Creating virtual environment .venv ...
%PYCMD% -m venv .venv
if errorlevel 1 goto VENV_ERR

echo [2/2] Installing PySide6, opencv-python-headless, numpy ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto PIP_ERR
goto LAUNCH

:CHECK_VENV
".venv\Scripts\python.exe" -m pip show opencv-python >nul 2>nul
if errorlevel 1 goto LAUNCH
echo Updating opencv-python to opencv-python-headless ...
".venv\Scripts\python.exe" -m pip uninstall -y opencv-python
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto PIP_ERR

:LAUNCH
echo Starting CutCraft Pro ...
".venv\Scripts\python.exe" cutcraft_app.py
if errorlevel 1 goto APP_ERR
exit /b 0

:VENV_ERR
echo.
echo [ERROR] Failed to create .venv.
pause
exit /b 1

:PIP_ERR
echo.
echo [ERROR] Failed to install required packages. Check your internet connection.
pause
exit /b 1

:APP_ERR
echo.
echo [ERROR] CutCraft Pro exited with an error. Check messages above or cutcraft_error.log.
pause
exit /b 1
