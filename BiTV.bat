@echo off
setlocal
cd /d "%~dp0"
set "BITV_ROOT=%~dp0"

if exist "%~dp0runtime\python\python.exe" (
  set "PATH=%~dp0runtime\python;%~dp0runtime\python\Scripts;%~dp0runtime\node;%PATH%"
  cd /d "%~dp0apps\desktop"
  "%~dp0runtime\python\python.exe" -m bitv_desktop
  if errorlevel 1 pause
  exit /b
)

if exist "%~dp0dist\BiTV-Windows\BiTV.bat" (
  call "%~dp0dist\BiTV-Windows\BiTV.bat"
  exit /b
)

echo Open dist\BiTV-Windows\BiTV.bat
echo The portable Windows build does not need Python or Node installed.
pause
