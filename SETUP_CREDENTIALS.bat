@echo off
cd /d "%~dp0"
call "%~dp0src\python.bat" -m src.credentials %*
set "CSUCI_EXIT=%errorlevel%"
pause
exit /b %CSUCI_EXIT%
