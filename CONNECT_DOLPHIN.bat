@echo off
cd /d "%~dp0"
call "%~dp0src\python.bat" -m src.setup_dolphin
if errorlevel 1 goto finish
echo.
echo Starting DOLPHIN. Keep this window open while you want the bot online.
call "%~dp0src\python.bat" -m src.dolphin --sync
:finish
set "CSUCI_EXIT=%errorlevel%"
pause
exit /b %CSUCI_EXIT%
