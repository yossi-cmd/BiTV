@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %ERRORLEVEL%==0 (
  set "PY=py -3.12"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3.12 is required.
    pause
    exit /b 1
  )
  set "PY=python"
)

if not exist "apps\desktop\.venv\Scripts\python.exe" (
  %PY% -m venv "apps\desktop\.venv"
)

"apps\desktop\.venv\Scripts\python.exe" -m pip install -q -r "apps\desktop\requirements.txt"
cd /d "%~dp0apps\desktop"
set "PYTHONPATH=%~dp0apps\desktop"
"%~dp0apps\desktop\.venv\Scripts\python.exe" -m bitv_desktop
if errorlevel 1 pause
