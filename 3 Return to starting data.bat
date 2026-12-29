@echo off
cd /d "%~dp0"
title ResourceHub: return to starting data
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Docker is not running. Start "Docker Desktop", wait until it says "Engine running", and try again.
  echo.
  pause
  exit /b 1
)
echo.
echo   This deletes everything that was done in the demonstration, also the letters in the local inbox,
echo   and makes the starting data again, for today. Your settings in .env stay.
echo   To keep it all, close this window now.
echo.
pause
if not exist .env copy .env.example .env >nul
docker compose down --volumes
docker compose up -d --build
if errorlevel 1 (
  echo.
  echo   That did not work. The last lines of the starting data were:
  docker compose logs --tail 5 starting-data
  echo.
  echo   Try "3 Return to starting data". If it still fails, the lines above say why.
  echo.
  pause
  exit /b 1
)
rem Open the page only when it answers, and after a minute in any case.
set /a tries=0
:ask
curl -s -f -o nul http://localhost:8000 && goto open
set /a tries+=1
if %tries% geq 60 goto open
timeout /t 1 /nobreak >nul
goto ask
:open
start "" http://localhost:8000
echo.
echo   ResourceHub is open:  http://localhost:8000
echo   The local inbox:      http://localhost:8025
echo   Sign in as nora@example.com or leo@example.com with the password demo-password
echo.
pause
