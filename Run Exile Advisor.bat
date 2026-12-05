@echo off
REM Starts Exile Advisor. First run installs the small "keyboard" library used for the hotkey.
cd /d "%~dp0"

REM Prefer the official Python launcher (py), then python. Actually run it, because
REM Windows ships a fake "python" that only opens the Microsoft Store.
set "PY="
py -3 -c "import tkinter" >nul 2>nul && set "PY=py -3"
if not defined PY (
  python -c "import tkinter" >nul 2>nul && set "PY=python"
)
if not defined PY (
  echo.
  echo  Python 3 isn't installed ^(or isn't on PATH^).
  echo.
  echo  1. Download it from https://www.python.org/downloads/
  echo  2. In the installer, tick "Add python.exe to PATH", then click Install Now.
  echo  3. Run this file again.
  echo.
  start "" https://www.python.org/downloads/
  pause
  exit /b
)

%PY% -c "import keyboard" >nul 2>nul
if errorlevel 1 (
  echo Installing hotkey library ^(one time^)...
  %PY% -m pip install --user keyboard
  if errorlevel 1 (
    echo Install failed. Take a screenshot of this window and open an issue at
    echo https://github.com/MrAnderson-101/exile-advisor/issues
    pause
    exit /b
  )
)

REM pythonw = no console window. Fall back to the console version if it's missing.
if "%PY%"=="py -3" (
  start "" pyw -3 exile_advisor.py || start "" py -3 exile_advisor.py
) else (
  start "" pythonw exile_advisor.py || start "" python exile_advisor.py
)
