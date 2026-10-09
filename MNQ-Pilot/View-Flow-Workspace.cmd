@echo off
cd /d "%~dp0"
echo Flow workspace: http://127.0.0.1:18770/orderflow-workspace.html
echo Read-only charts and research. Keep this window open.
echo If this port is already in use, use the existing workspace window.
start "" "http://127.0.0.1:18770/orderflow-workspace.html"
".venv\Scripts\python.exe" -B -m pilot.practice_desk --port 18770
pause
