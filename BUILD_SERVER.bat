@echo off
cd /d "%~dp0"
if /i "%~1"=="verify" goto verify
if not "%~1"=="" goto apply
set /p "CSUCI_APPROVAL=Enter the approved live dry-run code: "
call "%~dp0src\python.bat" -m src.builder apply --approval "%CSUCI_APPROVAL%"
goto finish
:apply
call "%~dp0src\python.bat" -m src.builder apply %*
goto finish
:verify
call "%~dp0src\python.bat" -m src.builder verify
:finish
set "CSUCI_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %CSUCI_EXIT%
