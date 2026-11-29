# BULK

Personal nutrition and weight tracker. Food logs and weigh-ins are stored locally in the browser with IndexedDB.

## Run on Windows

Install Node.js, then double-click `start-bulk.bat`. Keep the opened terminal window running and visit <http://localhost:5173/>. Close the terminal to stop the development server.

Alternatively, in PowerShell from this folder run:

```powershell
npm install
npm run dev -- --host 0.0.0.0
```

## Build

```powershell
npm run build
```

The production files are written to `dist/`.
