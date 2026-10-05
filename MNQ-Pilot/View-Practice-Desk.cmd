@echo off
cd /d "%~dp0"
start "" "http://127.0.0.1:18769/"
".venv\Scripts\python.exe" -B -m pilot.practice_desk
pause
