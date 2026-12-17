# Steam Radar

A lightweight Steam game discovery and regional price tracker.

## Stack

- React + TypeScript + Vite + Tailwind CSS frontend
- FastAPI + SQLite backend
- Steam Store public endpoints for search, app details, and regional pricing
- Telegram price alerts

## Development

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Copy `backend/.env.example` to `backend/.env` and configure optional Telegram credentials.

## Data accuracy

The app uses Steam's public store endpoints where available. Regional prices are fetched per country and cached. Missing or unavailable values are shown as unavailable; the app does not invent prices or rankings. SteamDB is linked as a reference, not scraped.

## Notes

A backend process must remain running for scheduled price monitoring. Telegram alerts require a bot token and chat ID. Web Push requires HTTPS in production.