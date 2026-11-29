@echo off
cd /d "%~dp0"
py -3 --version >nul 2>nul
if errorlevel 1 (
  python assyst_marker_prototype.py %*
) else (
  py -3 assyst_marker_prototype.py %*
)
if errorlevel 1 (
  echo.
  echo The program could not start. Check the Python 3 and Tkinter installation.
  pause
)
