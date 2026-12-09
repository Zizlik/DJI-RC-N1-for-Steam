@echo off
rem Spusti main.py z lokalniho venv (.venv), pokud existuje; jinak systemovy python.
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" main.py %*
) else (
    python main.py %*
)
pause
