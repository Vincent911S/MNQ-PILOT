@echo off
cd /d "%~dp0"
echo Market-data-only capture. Close competing Topstep sessions first.
echo This launcher cannot access your account or place orders.
".venv\Scripts\python.exe" -B -m pilot.orderflow_collect --connect
pause
