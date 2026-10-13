@echo off
cd /d "%~dp0"
echo Local Qwen advisory team. No broker connection or order authority.
echo Reads your market-only collector. Leave this window open; Ctrl+C stops reviews.
".venv\Scripts\python.exe" -B -m pilot.research_live --start
pause
