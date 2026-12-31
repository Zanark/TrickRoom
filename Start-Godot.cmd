@echo off
setlocal
set "PYTHONPATH=%~dp0src"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Run Setup-TrickRoom.ps1 first. Python 3.12 is required.
    exit /b 2
)
"%~dp0.venv\Scripts\python.exe" -B "%~dp0tools\start_godot.py" %*
if errorlevel 1 (
    echo TrickRoom Stage stopped with an error. See the message above.
    exit /b 2
)
