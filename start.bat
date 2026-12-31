@echo off
rem Opens the screen in your browser. Runs only on this computer.
cd /d "%~dp0"
rem The check also passes over the empty "python" that Windows ships to open its store.
py -3 -c "" >nul 2>nul
if not errorlevel 1 goto usepy
python -c "" >nul 2>nul
if not errorlevel 1 goto usepython
echo Python is missing. It is free. The download page opens now.
echo Install it, then double-click start.bat again.
start "" https://www.python.org/downloads/windows/
goto wait
:usepy
py -3 pensia.py
if errorlevel 1 goto wait
goto end
:usepython
python pensia.py
if errorlevel 1 goto wait
goto end
:wait
pause
:end
