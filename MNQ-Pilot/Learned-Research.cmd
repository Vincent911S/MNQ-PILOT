@echo off
cd /d "%~dp0"
if not exist ".venv-learned\Scripts\python.exe" (
  echo First run Setup-Learned-Research.cmd.
  pause
  exit /b 1
)
".venv-learned\Scripts\python.exe" -B -m pilot.learned_workbench
pause
