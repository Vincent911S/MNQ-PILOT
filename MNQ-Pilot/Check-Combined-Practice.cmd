@echo off
cd /d "%~dp0"
echo Read-only combined Practice preview. Stop other collectors/advisory first.
echo Shares one market connection with the analyst team; observes for 5 minutes.
".venv\Scripts\python.exe" -B -m pilot.practice_candidate --learned --preview-seconds 300
pause
