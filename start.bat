@echo off
REM Ghost Capital - Windows launcher. Needs Python 3.11-3.13 and Node.js 20+.
REM   start.bat          normal start, opens the browser
REM   start.bat /quiet   used by auto-start: minimised windows, no browser
cd /d %~dp0
set QUIET=
if /I "%~1"=="/quiet" set QUIET=1
title Ghost Capital setup

REM Each launch gets an id. Windows from an older launch see a newer id and close instead of restarting.
set RUNID=%RANDOM%%RANDOM%
> "%~dp0scripts\run.id" echo %RUNID%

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

REM -----------------------------------------------------------------------------------------------------------------------------------------------------
if not defined RUNID exit
REM Backend runs in its own window and restarts itself if it ever stops.
if defined QUIET ( start "Ghost Capital backend" /min cmd /k call "%~dp0scripts\run_backend.bat" %RUNID% ) else ( start "Ghost Capital backend" cmd /k call "%~dp0scripts\run_backend.bat" %RUNID% )
cd frontend
if not exist node_modules ( echo Installing frontend packages... & call npm install --no-audit --no-fund )
if not defined QUIET start "" cmd /c "timeout /t 12 >nul && start http://localhost:3000"
title Ghost Capital website
echo.
echo Ghost Capital is starting at http://localhost:3000
echo Keep this window and the backend window open while you use it. Both restart themselves if they stop.
:frontend
call npm run dev
set CUR=
set /p CUR=<"%~dp0scripts\run.id"
if not "%CUR%"=="%RUNID%" exit
echo.
echo The website stopped. Restarting in 5 seconds (close this window to stop it for good)...
timeout /t 5 /nobreak >nul
goto frontend

:freeport
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /C:":%1 " ^| findstr LISTENING') do (
  for /f "tokens=1" %%N in ('tasklist /FI "PID eq %%P" /NH') do (
    if /I "%%N"=="python.exe" ( echo Stopping previous backend on port %1 & taskkill /PID %%P /T /F >nul 2>&1 )
    if /I "%%N"=="node.exe" ( echo Stopping previous frontend on port %1 & taskkill /PID %%P /T /F >nul 2>&1 )
  )
)
exit /b
