@echo off
cd /d "%~dp0"
setlocal
set "PYTHONPATH=%CD%\src"
python -m pcb_artboard.studio
if errorlevel 1 pause
