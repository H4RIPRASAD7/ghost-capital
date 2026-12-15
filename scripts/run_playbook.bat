@echo off
REM Runs the market playbook backtests with the app's own Python. Output: scripts\playbook_results.json
cd /d %~dp0..
echo Running playbook backtests (about a minute)...
backend\.venv\Scripts\python scripts\playbook_backtest.py > scripts\playbook_log.txt 2>&1
echo Finished. You can close this window.
timeout /t 5 >nul
