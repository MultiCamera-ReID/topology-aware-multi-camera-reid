@echo off
cd /d "%~dp0"
docker compose --env-file artifacts/phase7.env -p scout7 -f docker-compose.yml -f compose.rehearsal.yml up -d --no-deps --wait web-review
if errorlevel 1 (
  echo Start Cameras.cmd must be running with the local phase 7 environment.
  pause
  exit /b 1
)
start "" "http://127.0.0.1:15180/release"
