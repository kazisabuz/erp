@echo off
REM ============================================================
REM  setup.bat - first time on a PC: venv, packages, .env, database tables, first superuser
REM  Before: PostgreSQL has the database "pos" and the ERP read-only login (README.md, steps 1-2)
REM ============================================================
cd /d D:\pos || (echo D:\pos not found & exit /b 1)
if not exist venv\Scripts\python.exe (
  echo Making the Python environment ...
  python -m venv venv || (echo Python 3.11+ is needed & exit /b 1)
)
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\pip.exe install -r requirements.txt || (echo pip install failed & exit /b 1)
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo .env was made from .env.example: open D:\pos\.env, fill in the passwords, then run setup.bat again.
  notepad .env
  exit /b 0
)
venv\Scripts\python.exe manage.py check || exit /b 1
venv\Scripts\python.exe manage.py migrate || exit /b 1
venv\Scripts\python.exe manage.py collectstatic --noinput >nul
echo.
echo Make a POS superuser (works even when the ERP database is down)?  Ctrl+C to skip.
venv\Scripts\python.exe manage.py createsuperuser
echo.
echo Done. Start the POS with run.bat and open http://localhost:8001/
