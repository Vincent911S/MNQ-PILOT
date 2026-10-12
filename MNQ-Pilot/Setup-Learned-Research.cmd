@echo off
setlocal
cd /d "%~dp0"
echo Setting up the separate OFFLINE research environment. No broker access.
if not exist ".venv-learned\Scripts\python.exe" (
  py -3.12 -m venv .venv-learned
  if errorlevel 1 goto failed
)
".venv-learned\Scripts\python.exe" -c "import sys; assert sys.version_info[:2] == (3,12), 'Python 3.12 required'"
if errorlevel 1 goto failed
".venv-learned\Scripts\python.exe" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto failed
".venv-learned\Scripts\python.exe" -m pip install -r requirements-learned.txt
if errorlevel 1 goto failed
".venv-learned\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
if exist ".venv-learned\kronos-assets" (
  ".venv-learned\Scripts\python.exe" -B -c "from pilot.kronos_research import verify_assets; verify_assets('.venv-learned/kronos-assets')"
) else (
  ".venv-learned\Scripts\python.exe" -B -m pilot.kronos_setup --output .venv-learned/kronos-assets
)
if errorlevel 1 goto failed
echo Setup complete. Open Learned-Research.cmd. Existing trading environment unchanged.
pause
exit /b 0
:failed
echo Setup stopped. Existing assets and incomplete downloads retained; see the message above.
pause
exit /b 1
