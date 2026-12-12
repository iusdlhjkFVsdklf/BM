@echo off
setlocal
cd /d "%~dp0"
title BlockMacro

rem Find Python 3.11+: first the "py" launcher, then "python".
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if defined PY goto found
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python"
if defined PY goto found

echo.
echo  Python 3.11 or newer was not found on this PC.
echo.
echo  1. Download Python from https://www.python.org/downloads/
echo  2. In the installer, tick "Add python.exe to PATH" at the bottom
echo     of the first screen, then click "Install Now".
echo  3. Close this window and double-click start.bat again.
echo.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:found
echo Using %PY%
echo Installing / checking the required packages (first time can take a minute)...
%PY% -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto pipfail
%PY% run.py %*
pause
exit /b 0

:pipfail
echo.
echo  Installing the required packages failed. See the messages above.
echo  Check your internet connection and try again.
echo.
pause
exit /b 1
