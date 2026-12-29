@echo off
cd /d "%~dp0"
title ResourceHub: check email
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Docker is not running. Start "Docker Desktop", wait until it says "Engine running", and try again.
  echo.
  pause
  exit /b 1
)
echo.
docker compose exec -T worker1 python /app/resend.py
echo.
pause
