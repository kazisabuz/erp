@echo off
REM pull.bat - get the latest code from GitHub, then bring this PC up to date
cd /d "%~dp0" || exit /b 1
git pull || exit /b 1
call update.bat
