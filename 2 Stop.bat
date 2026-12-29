@echo off
cd /d "%~dp0"
title ResourceHub: stop
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Docker is not running. Start "Docker Desktop", wait until it says "Engine running", and try again.
  echo.
  pause
  exit /b 1
)
docker compose stop
echo.
echo   ResourceHub is stopped. All data is kept for the next start.
echo.
pause
