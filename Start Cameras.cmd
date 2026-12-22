@echo off
cd /d "%~dp0"
".venv-main\Scripts\python.exe" -m scripts.processing.launch
if errorlevel 1 pause
