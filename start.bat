@echo off
rem Double-click this on Windows: it asks what you are looking for and shows the first jobs.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 scanner\start.py & pause & exit /b)
python -c "" >nul 2>nul && (python scanner\start.py & pause & exit /b)
echo Python is missing. Get it here, install it, then double-click this file again:
echo https://www.python.org/downloads/
pause
