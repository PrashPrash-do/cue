@echo off
setlocal
cd /d "%~dp0"

if not exist .venv (
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo Python 3.10 or newer is needed. Install it from python.org, then run this again.
    pause
    exit /b 1
  )
)

call .venv\Scripts\activate.bat
if errorlevel 1 (
  echo Cue could not start its local Python environment.
  echo Delete the .venv folder and run start.bat again.
  pause
  exit /b 1
)

python -m pip install --quiet -r requirements-desktop.txt
if errorlevel 1 (
  echo Desktop-control packages did not install. Trying the core packages only.
  python -m pip install --quiet -r requirements.txt
  if errorlevel 1 (
    echo Cue could not install its Python packages. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

python -m cue %*
if errorlevel 1 (
  echo.
  echo Cue stopped with an error. Read the message above.
  pause
)
