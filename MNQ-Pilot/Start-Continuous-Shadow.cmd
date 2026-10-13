@echo off
cd /d "%~dp0"
echo Continuous Kronos/Qwen research and native Nautilus simulation. No broker orders.
echo Start Collect-Continuous-Research.cmd separately and enter credentials locally.
echo Existing simulated account limits remain; file rotation never resets them.
".venv-learned\Scripts\python.exe" -B -m pilot.research_live --start --continuous-shadow
pause
