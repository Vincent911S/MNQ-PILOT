@echo off
cd /d "%~dp0"
echo Read-only 20-minute connection and warmup check. No broker orders.
".venv\Scripts\python.exe" -B -m pilot.practice_candidate --preview-seconds 1200
pause
