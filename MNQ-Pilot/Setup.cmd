@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
where py >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.11 or newer from python.org, including the Windows Python launcher.
  exit /b 1
)
py -3 -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11 or newer is required'"
if errorlevel 1 exit /b 1
py -3 -m venv .venv
if errorlevel 1 exit /b 1
:install
if exist ".venv\pilot-ready" exit /b 0
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -c "from pathlib import Path; Path('.venv/pilot-ready').touch()"
exit /b 0
