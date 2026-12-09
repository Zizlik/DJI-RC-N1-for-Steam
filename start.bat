@echo off
rem Starts main.py with the local virtual environment (.venv) when there is one,
rem otherwise with the Python found on PATH. Arguments are passed on to main.py,
rem for example:  start.bat --log
title DJI RC-N1 - gamepad
cd /d "%~dp0"

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

"%PY%" --version >nul 2>nul
if errorlevel 1 goto nopython

"%PY%" main.py %*
goto end

:nopython
echo.
echo   Python was not found.
echo   Install Python 3 from https://www.python.org/downloads/
echo   and tick "Add python.exe to PATH" in the installer. Then run:
echo.
echo       pip install -r requirements.txt
echo.

:end
pause
