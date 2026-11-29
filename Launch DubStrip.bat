@echo off
setlocal
title DubStrip
cd /d "%~dp0"

rem --- Resolve ONE exact python.exe and use it for everything (check, install, launch).
rem     Prefer the "py" launcher's default Python, fall back to python on PATH.
set "PYEXE="
for /f "delims=" %%i in ('py -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE for /f "delims=" %%i in ('python -c "import sys; print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE (
    echo Python was not found.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

rem --- Windowless twin (pythonw.exe) sitting next to python.exe, if there is one
set "PYWEXE=%PYEXE:python.exe=pythonw.exe%"
if not exist "%PYWEXE%" set "PYWEXE=%PYEXE%"

rem --- Make sure PySide6 is installed for THAT Python (asks first) ---
"%PYEXE%" -c "import PySide6" >nul 2>nul
if errorlevel 1 (
    echo Using Python: %PYEXE%
    echo PySide6 ^(the GUI library^) is not installed for this Python.
    choice /c YN /m "Install it now with pip"
    if errorlevel 2 (
        echo Cancelled.
        pause
        exit /b 1
    )
    "%PYEXE%" -m pip install PySide6
    "%PYEXE%" -c "import PySide6" >nul 2>nul
    if errorlevel 1 (
        echo.
        echo PySide6 still can't be imported - see the messages above.
        pause
        exit /b 1
    )
)

where ffprobe >nul 2>nul || echo Note: ffmpeg/ffprobe not found on PATH - scanning will be disabled until it is installed.

rem --- Launch with the same Python, no console window ---
start "" "%PYWEXE%" "%~dp0dubstrip.py"
endlocal
