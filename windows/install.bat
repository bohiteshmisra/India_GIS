@echo off
REM ===================================================================
REM  India GIS Data Portal - one-time setup on Windows 10/11 / Server
REM  Requires 64-bit Python 3.11-3.13 on PATH (https://www.python.org/downloads/)
REM  Run from the project folder:  windows\install.bat [--demo]
REM  If a wheelhouse\ folder is present (deployable zip) packages install offline.
REM ===================================================================
setlocal
cd /d "%~dp0\.."

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found on PATH. Install 64-bit Python 3.11, 3.12 or 3.13 and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
python -c "import sys,struct; v=sys.version_info[:2]; ok=(3,11)<=v<=(3,13) and struct.calcsize('P')==8; print('Python %%d.%%d %%d-bit' %% (v[0],v[1],struct.calcsize('P')*8)); sys.exit(0 if ok else 1)"
if errorlevel 1 (
  echo [ERROR] Need 64-bit Python 3.11 - 3.13.
  pause
  exit /b 1
)

if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || exit /b 1
)
call .venv\Scripts\activate.bat

if exist wheelhouse (
  echo Installing packages offline from wheelhouse\ ...
  python -m pip install --no-index --find-links wheelhouse --upgrade pip >nul 2>nul
  pip install --no-index --find-links wheelhouse -r requirements-windows.txt || goto :fail
) else (
  echo Installing packages from PyPI...
  python -m pip install --upgrade pip
  pip install -r requirements-windows.txt || goto :fail
)

if not exist .env (
  copy .env.example .env >nul
  echo Created .env - edit ADMIN_API_KEY and DATAGOV_API_KEY before going live.
)
if not exist data mkdir data
if not exist logs mkdir logs

python -c "from app.db import init_db; init_db(); print('Database ready')" || goto :fail

if /I "%~1"=="--demo" (
  echo Loading demonstration data...
  python scripts\seed_demo.py
)

echo.
echo Setup complete. Start the portal with:  windows\run.bat
echo Then open http://localhost:8080
endlocal
exit /b 0

:fail
echo [ERROR] Installation failed - see messages above.
pause
exit /b 1
