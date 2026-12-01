@echo off
cd /d "%~dp0"
echo Starting Tamil Nadu Job & Company Finder on http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
pause
