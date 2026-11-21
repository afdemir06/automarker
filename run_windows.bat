@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python assyst_marker_prototype.py %*
) else (
  py -3 assyst_marker_prototype.py %*
)
if errorlevel 1 (
  echo.
  echo Program baslatilamadi. Python 3 ve Tkinter kurulumunu kontrol edin.
  pause
)
