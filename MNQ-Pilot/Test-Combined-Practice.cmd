@echo off
cd /d "%~dp0"
echo Gated combined Practice test. Reviewed shadow, fresh preview and exact local consent required.
".venv\Scripts\python.exe" -B -m pilot.practice_candidate --learned --execute
pause
