@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup.cmd first.
  pause
  exit /b 1
)
rem Refuses execution until the exact local manifest is approved and confirmed.
".venv\Scripts\python.exe" -B -m pilot.practice_smoke --execute
pause
