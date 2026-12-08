@echo off
REM Checks the installation: Python packages, database, and outbound access to the live data APIs.
setlocal
cd /d "%~dp0\.."
if not exist .venv\Scripts\python.exe (
  echo Run windows\install.bat first.
  exit /b 1
)
.venv\Scripts\python.exe scripts\verify_install.py
endlocal
pause
