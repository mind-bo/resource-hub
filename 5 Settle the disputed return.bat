@echo off
cd /d "%~dp0"
title ResourceHub: the operator
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Docker is not running. Start "Docker Desktop", wait until it says "Engine running", and try again.
  echo.
  pause
  exit /b 1
)
echo.
echo   The returns that an operator has to settle, with what both sides say:
echo.
docker compose exec -T -e OPERATOR_KEY=demo-operator a python /app/settle.py
echo.
set /p code=  Which item? Type its code, such as EQ-1031, or only press Enter to leave: 
if "%code%"=="" exit /b 0
set /p outcome=  Did it come back? Type back or lost: 
docker compose exec -T -e OPERATOR_KEY=demo-operator a python /app/settle.py %code% %outcome%
echo.
pause
