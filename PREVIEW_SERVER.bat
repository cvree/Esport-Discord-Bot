@echo off
cd /d "%~dp0"
if /i "%~1"=="live" goto live
call "%~dp0src\python.bat" -m src.builder offline
if errorlevel 1 goto finish
call "%~dp0src\python.bat" -m src.site
if errorlevel 1 goto finish
start "" "%~dp0preview\index.html"
goto finish
:live
shift
call "%~dp0src\python.bat" -m src.builder preview %1
:finish
set "CSUCI_EXIT=%errorlevel%"
if "%~1"=="" pause
exit /b %CSUCI_EXIT%
