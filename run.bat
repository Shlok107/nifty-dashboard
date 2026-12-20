@echo off
rem Starts the dashboard with Python only. Safe to run again at any time.
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"

"%PY%" -m pip --version >nul 2>&1
if not errorlevel 1 goto install

set "BASE="
for %%C in ("py -3" "python" "python3") do (
  if not defined BASE (
    %%~C -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "BASE=%%~C"
  )
)
if not defined BASE (
  echo Python 3.10 or newer is needed: https://www.python.org/downloads/
  exit /b 1
)
%BASE% -m venv .venv
if errorlevel 1 exit /b 1

:install
rem install only when the list changed, so a normal start works offline
fc /b backend\requirements.txt .venv\installed.txt >nul 2>&1
if not errorlevel 1 goto start
"%PY%" -m pip install --disable-pip-version-check -r backend\requirements.txt
if errorlevel 1 exit /b 1
copy /y backend\requirements.txt .venv\installed.txt >nul

:start
if not exist .env copy .env.example .env >nul
cd backend
"..\%PY%" -m app.main
