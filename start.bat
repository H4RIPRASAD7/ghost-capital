@echo off
REM Paper Trading Terminal - Windows launcher. Needs Python 3.11-3.13 and Node.js 20+.
cd /d %~dp0
title Paper Terminal setup

REM Stop a previous run of this app (only python/node processes on ports 8000 and 3000)
call :freeport 8000
call :freeport 3000

if exist backend\.venv\Scripts\python.exe goto deps
set PY=
for %%V in (3.13 3.12 3.11) do (
  if not defined PY ( py -%%V -c "import sys" >nul 2>&1 && set PY=py -%%V )
)
if not defined PY set PY=python
echo Creating Python environment with: %PY%
%PY% -m venv backend\.venv
if errorlevel 1 ( echo Could not create the Python environment. Install Python 3.12 from python.org. & pause & exit /b 1 )

:deps
echo Installing backend packages (first run takes a few minutes)...
backend\.venv\Scripts\python -m pip install -q --upgrade pip
backend\.venv\Scripts\python -m pip install -q -r backend\requirements.txt
if errorlevel 1 ( echo Backend install failed - see the messages above. & pause & exit /b 1 )
backend\.venv\Scripts\python scripts\setup_env.py

where node >nul 2>&1
if errorlevel 1 ( echo Node.js is not installed. Get the LTS version from nodejs.org, then run start.bat again. & pause & exit /b 1 )

start "Paper Terminal backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
cd frontend
if not exist node_modules ( echo Installing frontend packages... & call npm install --no-audit --no-fund )
start "" cmd /c "timeout /t 12 >nul && start http://localhost:3000"
echo.
echo Paper Terminal is starting. Your browser will open http://localhost:3000
echo Keep this window and the backend window open while you use it.
call npm run dev
exit /b

:freeport
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%1 " ^| findstr LISTENING') do (
  for /f "tokens=1" %%N in ('tasklist /FI "PID eq %%P" /NH') do (
    if /I "%%N"=="python.exe" ( echo Stopping previous backend on port %1 & taskkill /PID %%P /T /F >nul 2>&1 )
    if /I "%%N"=="node.exe" ( echo Stopping previous frontend on port %1 & taskkill /PID %%P /T /F >nul 2>&1 )
  )
)
exit /b
