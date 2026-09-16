@echo off
cd /d "%~dp0"
call Setup.cmd
if errorlevel 1 goto end
".venv\Scripts\python.exe" -m pilot.launch practice
:end
pause
