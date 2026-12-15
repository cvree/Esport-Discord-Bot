@echo off
cd /d "%~dp0"
call "%~dp0src\python.bat" -m src.dolphin %*
:finish
set "CSUCI_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %CSUCI_EXIT%
