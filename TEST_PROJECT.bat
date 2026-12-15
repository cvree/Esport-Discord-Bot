@echo off
cd /d "%~dp0"
call "%~dp0src\python.bat" -m tests.run %*
:finish
set "CSUCI_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %CSUCI_EXIT%
