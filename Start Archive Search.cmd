@echo off
cd /d "%~dp0"
if not defined API_BASE_URL set "API_BASE_URL=http://127.0.0.1:8004"
set "ARCHIVE_ROLE=text"
echo Starting archive photo and text search worker for %API_BASE_URL%
".venv-worker\Scripts\python.exe" -u -m scripts.processing.archive_worker
if errorlevel 1 pause
