@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run Setup.cmd first, then reopen this read-only check.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -B -m pilot.practice_preflight
pause
