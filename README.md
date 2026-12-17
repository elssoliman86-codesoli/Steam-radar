# Steam Radar

Steam game discovery and regional price tracking, with a React frontend, FastAPI backend, and Android APK build.

## Android APK

GitHub Actions builds a debug APK:
1. Open the repository's **Actions** tab.
2. Select **Build Android APK**.
3. Press **Run workflow**.
4. When the run finishes, download **steam-radar-debug-apk** from Artifacts.
5. Extract the ZIP and install `app-debug.apk` on Android. Allow installs from your browser or file manager if prompted.

The APK is an Android WebView wrapper. It does not include the backend.

## Backend connection

Open **Settings** in the app and enter the backend API base URL, including `/api`:
- Backend on the same phone in Termux: `http://127.0.0.1:8000/api`
- Remote backend: `https://your-domain.example/api`

The backend must be running and reachable for search, prices, watchlists, and scheduled checks. For monitoring while the app is closed, deploy the backend on an always-on server. Telegram alerts are configured in backend `.env` with `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

## Run backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Data limitations

Steam Store public endpoints are unofficial and may change or be rate-limited. Discovery seed lists are curated rather than a complete Steam catalog. Steam does not expose a universal authoritative all-games popularity ranking. Prices may be unavailable for some games or regions.
