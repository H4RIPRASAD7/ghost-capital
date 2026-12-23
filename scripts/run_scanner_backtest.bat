@echo off
REM Runs the scanner robot backtests with the app's own Python. Output: scripts\scanner_results.json
cd /d %~dp0..
echo Running scanner backtests (downloads about 250 price histories the first time, 5 to 15 minutes)...
backend\.venv\Scripts\python scripts\scanner_backtest.py > scripts\scanner_log.txt 2>&1
echo Finished. You can close this window.
timeout /t 5 >nul
