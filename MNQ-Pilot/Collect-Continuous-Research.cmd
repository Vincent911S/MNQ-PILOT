@echo off
cd /d "%~dp0"
echo Continuous market-data-only capture. One connection, one session, up to 24 hours or 8 GiB.
echo Keep 2 GiB free. A disconnect stops capture; restart manually in a new run.
echo This launcher cannot access your account or place orders.
".venv\Scripts\python.exe" -B -m pilot.orderflow_collect --connect --continuous
pause
