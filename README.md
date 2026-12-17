# Steam Radar

A lightweight Steam discovery and regional price tracker with a React PWA-ready frontend and FastAPI backend.

## Features
- Steam game search and regional store pricing
- Discover and Top 50 starter catalog views
- Watchlist with country-specific target prices
- Scheduled price checks and Telegram alerts
- SQLite persistence and responsive dark gaming UI

## Run locally

Backend:
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env and optionally set Telegram credentials
uvicorn app.main:app --reload
```

Frontend (new terminal):
```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. API docs: http://localhost:8000/docs.

## Important data notes
Steam Store public endpoints are used for search and app details. Steam's public endpoints do not provide a complete authoritative all-games popularity ranking or a universal top-50 feed; the initial discovery lists are curated seed App IDs, while search is live. Price monitoring uses regional store responses. Missing prices are never fabricated. Respect Steam rate limits and provider terms.

The backend must remain running for scheduled monitoring. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in backend/.env to enable alerts. Do not expose bot credentials in frontend code.