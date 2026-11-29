@echo off
cd /d "%~dp0"
if not exist "node_modules\vite\bin\vite.js" (
  echo Installing BULK dependencies. This may take a minute...
  call npm install
  if errorlevel 1 goto install_failed
)
echo Starting BULK at http://localhost:5173/
echo Keep this terminal open while using the app. Close it to stop the server.
call npm run dev -- --host 127.0.0.1 --port 5173 --strictPort --open
if errorlevel 1 (
  echo BULK could not start. If port 5173 is busy, close the other development server and try again.
  pause
)
goto finished

:install_failed
echo Dependency installation failed. Check your internet connection and Node.js installation.
pause

:finished
pause
