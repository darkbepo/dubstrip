@echo off
rem Runs the app WITH a console and keeps the window open afterwards,
rem so any error message stays visible.
title DubStrip (debug)
cd /d "%~dp0"
set "PYEXE="
for /f "delims=" %%i in ('py -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE (
    echo Python was not found on PATH.
    pause
    exit /b 1
)
echo Python used:  %PYEXE%
"%PYEXE%" -c "import sys; print('Version:      ', sys.version.split()[0])"
"%PYEXE%" -c "import PySide6; print('PySide6:      ', PySide6.__version__)" 2>nul || echo PySide6:       NOT installed for this Python  -^>  "%PYEXE%" -m pip install PySide6
where ffprobe >nul 2>nul && echo ffprobe:       found || echo ffprobe:       NOT found on PATH
echo.
echo Starting the app... (this window shows any errors)
echo.
"%PYEXE%" "%~dp0dubstrip.py"
echo.
echo The app exited with code %errorlevel%.
if exist dubstrip_error.log (
    echo.
    echo ---- dubstrip_error.log ----
    type dubstrip_error.log
)
echo.
pause
