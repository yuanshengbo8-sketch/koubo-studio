@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
echo ==================================================
echo   KouboStudio - Install (first time only)
echo ==================================================

rem 1. Find Python 3.10-3.12 (3.13+ is missing some packages)
set PY=
for %%v in (3.12 3.11 3.10) do (
  if not defined PY (
    py -%%v -c "import sys" >nul 2>nul && set "PY=py -%%v"
  )
)
if not defined PY (
  python -c "import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,12) else 1)" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo [X] No suitable Python found. This app needs Python 3.10, 3.11 or 3.12.
  for /f "delims=" %%i in ('python --version 2^>nul') do echo     Found: %%i ^(too new or too old^)
  echo     Please install Python 3.12 from https://www.python.org/downloads/
  echo     ^(scroll down to "Looking for a specific release"^). Keep your other versions.
  echo     IMPORTANT: tick "Add python.exe to PATH" during install, then run this again.
  pause
  exit /b 1
)
for /f "delims=" %%i in ('%PY% --version') do echo Using %%i

rem 2. Virtual environment (rebuild if wrong version)
if exist ".venv\Scripts\python.exe" (
  .venv\Scripts\python -c "import sys; sys.exit(0 if (3,10)<=sys.version_info[:2]<=(3,12) else 1)" >nul 2>nul || (
    echo Old environment uses a wrong Python version, rebuilding...
    rmdir /s /q .venv
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo [1/2] Creating virtual environment...
  %PY% -m venv .venv || (echo [X] Failed to create venv & pause & exit /b 1)
) else (
  echo [1/2] Environment exists, continuing...
)
set VPY=.venv\Scripts\python
%VPY% -m pip install -q -U pip --timeout 30 >nul 2>nul || %VPY% -m pip install -q -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple >nul 2>nul

rem 3. Install components from requirements.txt (official source first, then Tsinghua mirror)
echo [2/2] Installing components...
set NBAD=0
findstr /r /c:"^[^#]" requirements.txt >nul 2>nul || goto summary
%VPY% -m pip install -q -r requirements.txt --timeout 30 && goto summary
echo    Default source failed, retrying with Tsinghua mirror...
%VPY% -m pip install -q -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --timeout 30 || set NBAD=1

:summary

echo.
echo ==================================================
echo ==================================================
if !NBAD! EQU 0 (
  echo [OK] Done. Double-click start_windows.bat to launch.
) else (
  echo [WARN] Some components failed to install ^(usually a network problem^).
  echo     Just run this script again - it only installs what is missing.
  echo     If it still fails, send a screenshot of this window to the author.
)
pause
exit /b 0
