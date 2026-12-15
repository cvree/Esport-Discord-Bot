@echo off
cd /d "%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\install.ps1"
:finish
set "CSUCI_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %CSUCI_EXIT%
