@echo off
cd /d "%~dp0"
echo Offline Practice readiness check. No login, account changes or orders.
".venv\Scripts\python.exe" -B -m pilot.combined_readiness
pause
