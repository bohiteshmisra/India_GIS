@echo off
REM Start the portal in the foreground (Ctrl+C to stop). For a background service use install_service.ps1
setlocal
cd /d "%~dp0\.."
if not exist .venv\Scripts\python.exe (
  echo Run windows\install.bat first.
  exit /b 1
)
.venv\Scripts\python.exe run.py
endlocal
