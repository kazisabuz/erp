@echo off
REM ============================================================
REM  update.bat - after "git pull": packages, database tables, static files
REM ============================================================
cd /d D:\pos || (echo D:\pos not found & exit /b 1)
if not exist venv\Scripts\python.exe (echo run setup.bat first & exit /b 1)
if not exist D:\db_backups mkdir D:\db_backups
for /f "tokens=1-3 delims=/-. " %%a in ("%date%") do set D=%%c%%b%%a
echo Backing up the pos database to D:\db_backups\pos_%D%.dump  (needs pg_dump in PATH; asks for the password)
pg_dump -U pos -h localhost -F c -f D:\db_backups\pos_%D%.dump pos || echo (backup skipped - make one yourself before big updates)
venv\Scripts\pip.exe install -r requirements.txt -q
venv\Scripts\python.exe manage.py migrate || (echo migrate failed - see above & exit /b 1)
venv\Scripts\python.exe manage.py collectstatic --noinput >nul
echo.
echo Updated. Restart the POS (run.bat).
