@echo off
REM ============================================================
REM  update.bat - after "git pull": packages, database tables, static files
REM ============================================================
cd /d "%~dp0" || exit /b 1
if not exist venv\Scripts\python.exe (echo run setup.bat first & exit /b 1)
if not exist D:\db_backups mkdir D:\db_backups
for /f "tokens=1-3 delims=/-. " %%a in ("%date%") do set D=%%c%%b%%a
echo Backing up the pos database to D:\db_backups\pos_%D%.dump  (needs pg_dump in PATH; asks for the password)
pg_dump -U pos -h localhost -F c -f D:\db_backups\pos_%D%.dump pos || echo (backup skipped - make one yourself before big updates)
venv\Scripts\pip.exe install -r requirements.txt -q
if not exist finance\migrations\0001_initial.py (
  echo Making the first migrations of the accounts apps ^(once; then commit them to Git^) ...
  venv\Scripts\python.exe manage.py makemigrations appauth sales finance apifinance || exit /b 1
)
if not exist hr\migrations\0001_initial.py (
  echo Making the migrations of employees / suppliers ^(once; then commit them to Git^) ...
  venv\Scripts\python.exe manage.py makemigrations hr || exit /b 1
)
if not exist pos\migrations\0001_initial.py (
  echo Making the migrations of the POS tables ^(once; then commit them to Git^) ...
  venv\Scripts\python.exe manage.py makemigrations pos sales || exit /b 1
)
venv\Scripts\python.exe manage.py migrate || (echo migrate failed - see above & exit /b 1)
venv\Scripts\python.exe manage.py install_finance_sql --starter || (echo installing the accounts functions failed - see above & exit /b 1)
venv\Scripts\python.exe manage.py setup_pos_accounts
venv\Scripts\python.exe manage.py collectstatic --noinput >nul
echo.
echo Updated. Restart the POS (run.bat).
