@echo off
REM ============================================================
REM  push.bat - save your changes to GitHub. Never sends .env, venv, dumps or backups (.gitignore).
REM ============================================================
cd /d "%~dp0" || exit /b 1
git add -A
git diff --cached --name-only | findstr /i /r "\.env$ \.dump$ \.dmp$ \.backup$ \.bak$ venv/" >nul && (
  echo A secret or dump file is about to be committed - stopping. Check .gitignore.
  git reset -q
  exit /b 1
)
git status --short
set /p MSG=Message for this change: 
if "%MSG%"=="" set MSG=update
git commit -m "%MSG%" && git push
