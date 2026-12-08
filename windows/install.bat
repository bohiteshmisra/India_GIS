@echo off
REM ===================================================================
REM  India GIS Data Portal - one-time setup on Windows 10/11 / Server
REM  Requires Python 3.10+ on PATH (https://www.python.org/downloads/)
REM  Run from the project folder:  windows\install.bat [--demo]
REM ===================================================================
setlocal
cd /d "%~dp0\.."

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found on PATH. Install Python 3.10+ and tick "Add python.exe to PATH".
  exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || exit /b 1

if not exist .env (
  copy .env.example .env >nul
  echo Created .env - edit ADMIN_API_KEY and DATAGOV_API_KEY before going live.
)
if not exist data mkdir data
if not exist logs mkdir logs

python -c "from app.db import init_db; init_db(); print('Database ready')" || exit /b 1

if /I "%~1"=="--demo" (
  echo Loading demonstration data...
  python scripts\seed_demo.py
)

echo.
echo Setup complete. Start the portal with:  windows\run.bat
echo Then open http://localhost:8080
endlocal
