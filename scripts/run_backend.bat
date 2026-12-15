@echo off
REM Keeps the Ghost Capital backend running: if it stops or crashes, it starts again after 5 seconds.
title Ghost Capital backend
cd /d %~dp0..\backend
set MYID=%~1
:loop
echo [%date% %time%] starting backend
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
set CODE=%errorlevel%
set CUR=
set /p CUR=<"%~dp0run.id"
if defined MYID if not "%CUR%"=="%MYID%" exit
echo [%date% %time%] backend stopped (exit code %CODE%). Restarting in 5 seconds - close this window to stop it for good.
echo [%date% %time%] backend stopped, exit code %CODE% >> "%~dp0backend_restarts.log"
timeout /t 5 /nobreak >nul
goto loop
