# BULK nutrition tracker

BULK is a personal calorie, macro, and weight tracker. It is available as a React app (`npm run dev`) and as a Streamlit app (`streamlit run streamlit_app.py`). The Streamlit version stores foods, weights, and targets in SQL.

## Run Streamlit locally

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Without configuration, Streamlit uses a local SQLite file named `bulk.db`.

## Deploy to Streamlit Community Cloud

1. Go to <https://share.streamlit.io/> and sign in with the GitHub account that can access this repository.
2. Create an app from `shlokdhama/calorie-tracker`, branch `master`, main file `streamlit_app.py`.
3. Provision a hosted PostgreSQL database (for example, Supabase or Neon) and add its SQLAlchemy URL in the app's **Settings → Secrets**:

   ```toml
   [database]
   url = "postgresql+psycopg://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
   ```

The URL is a credential. Keep it in Streamlit Secrets; never commit it to GitHub or enter it in chat. Streamlit Community Cloud does not guarantee persistence for local files, so configure the hosted database before using the deployed tracker for real entries. The app initializes its tables and default targets on first launch.

## Build the React version

```powershell
npm install
npm run build
```
