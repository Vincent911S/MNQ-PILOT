@echo off
cd /d "%~dp0"
echo Creates a separate DISARMED combined Practice manifest. No orders or login.
".venv\Scripts\python.exe" -B -m pilot.practice_candidate --learned --prepare
pause
