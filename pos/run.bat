@echo off
REM run.bat - start the POS on this PC (port 8001; the ERP keeps 8000).  Ctrl+C stops it.
cd /d "%~dp0" || exit /b 1
venv\Scripts\python.exe manage.py runserver 0.0.0.0:8001
