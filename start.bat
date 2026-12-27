@echo off
rem Double-click this on Windows: it asks what you are looking for and shows the first jobs.
cd /d "%~dp0"
if not exist scanner\start.py (
  echo This file is still inside the zip. Close this window, right-click the zip, choose "Extract All",
  echo and double-click start.bat in the new folder.
  pause
  exit /b
)
echo Starting. The first time this can take a minute or two.
rem On a new PC this first line makes Python finish its own setup. It shows how far it is, so only its errors are hidden.
py -3 -c "import sys; assert sys.version_info[1] > 8" 2>nul && (py -3 scanner\start.py & pause & exit /b)
python -c "import sys; assert sys.version_info[1] > 8" >nul 2>nul && (python scanner\start.py & pause & exit /b)
echo Python 3.9 or newer is missing. Get it here, install it, then double-click this file again:
echo https://www.python.org/downloads/
pause
