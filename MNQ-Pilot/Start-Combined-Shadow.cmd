@echo off
cd /d "%~dp0"
echo Combined Kronos, Qwen and Nautilus research. No broker orders.
echo Stop the separate automatic advisory first. Then start your market-only collector.
".venv-learned\Scripts\python.exe" -B -m pilot.research_live --start --combined-shadow
pause
