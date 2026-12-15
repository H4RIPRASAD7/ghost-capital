@echo off
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Ghost Capital.bat" >nul 2>&1
echo Auto-start removed. Ghost Capital will only start when you run start.bat.
timeout /t 6 >nul
