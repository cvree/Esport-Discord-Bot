@echo off
if exist "%~dp0..\.local\python\python.exe" (
    "%~dp0..\.local\python\python.exe" %*
    exit /b
)
if exist "%~dp0..\.venv\Scripts\python.exe" (
    "%~dp0..\.venv\Scripts\python.exe" %*
    exit /b
)
where.exe py >nul 2>nul
if not errorlevel 1 (
    py -3 %*
    exit /b
)
echo Python was not found. Run INSTALL.bat and try again.
exit /b 1
