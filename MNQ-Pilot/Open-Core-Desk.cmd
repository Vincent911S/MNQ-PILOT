@echo off
cd /d "%~dp0"
echo Core read-only desk: http://127.0.0.1:18773/
echo No credentials or broker orders. Leave this window open.
".venv\Scripts\python.exe" -B -m pilot.core_desk
pause
