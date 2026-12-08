@echo off
REM Copies the SQLite database to backups\ with a date stamp. Schedule daily via Task Scheduler.
setlocal
cd /d "%~dp0\.."
if not exist backups mkdir backups
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"') do set TS=%%i
.venv\Scripts\python.exe -c "import sqlite3; s=sqlite3.connect('data/gisportal.db'); d=sqlite3.connect('backups/gisportal_%TS%.db'); s.backup(d); d.close(); s.close(); print('backup ok')"
endlocal
