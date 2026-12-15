@echo off
REM Makes Ghost Capital start by itself (minimised) whenever you sign in to Windows.
pushd "%~dp0.."
set ROOT=%CD%
popd
set STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup
> "%STARTUP%\Ghost Capital.bat" echo @echo off
>> "%STARTUP%\Ghost Capital.bat" echo cd /d "%ROOT%"
>> "%STARTUP%\Ghost Capital.bat" echo start "Ghost Capital" /min cmd /c start.bat /quiet
echo Done: Ghost Capital will now start automatically when you sign in to Windows.
echo To undo it, run scripts\remove_autostart.bat
timeout /t 8 >nul
