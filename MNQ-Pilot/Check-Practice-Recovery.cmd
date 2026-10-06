@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -B -m pilot.practice_recovery_check
pause
