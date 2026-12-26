@echo off
setlocal
where.exe python.exe >nul 2>&1
if not errorlevel 1 (
  python.exe -I -B -X utf8 "%~dp0qe_start.py" --open
) else (
  py.exe -3 -I -B -X utf8 "%~dp0qe_start.py" --open
)
if errorlevel 1 (
  echo Open START.html for help. Python 3.11 or later is required.
  pause
  exit /b 2
)
exit /b 0
