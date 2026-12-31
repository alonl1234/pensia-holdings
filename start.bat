@echo off
rem Opens the screen in your browser. Runs only on this computer.
cd /d "%~dp0"
where py >nul 2>nul && goto usepy
where python >nul 2>nul && goto usepython
echo Python is missing. It is free. The download page opens now.
echo Install it, then double-click start.bat again.
start "" https://www.python.org/downloads/windows/
goto wait
:usepy
py -3 scripts\screen.py
if errorlevel 1 goto wait
goto end
:usepython
python scripts\screen.py
if errorlevel 1 goto wait
goto end
:wait
pause
:end
