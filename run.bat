@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [setup] Creating virtual environment and installing dependencies...
  python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
  if errorlevel 1 (
    echo [setup] Failed to install dependencies.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" main.py %*
if errorlevel 1 pause
