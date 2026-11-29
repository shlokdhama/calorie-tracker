# BULK nutrition tracker

A local nutrition and weight tracker for recording food values you enter yourself. The app includes dated meal logs, calorie and macro progress, editable targets, a weight trend, and JSON/CSV backup tools. Food and weight data are saved in the browser's IndexedDB database and remain available in the same browser profile between visits.

## Start on Windows

Double-click `start-bulk.bat`. It installs Node dependencies if needed, starts the local app, and opens it in your browser at <http://localhost:5173/>. Keep the terminal window open while using the app; closing it stops the local server. Run the same file again to start it later.

To start it manually from PowerShell in this folder:

```powershell
npm install
npm run dev -- --host 127.0.0.1 --open
```

Use the app's JSON export periodically to keep a separate backup of your records.

## Production build

```powershell
npm run build
```
