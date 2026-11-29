@echo off
cd /d "%~dp0"
echo Starting BULK at http://localhost:5173/
echo Keep this window open while using the app.
call npm run dev -- --host 0.0.0.0
pause
