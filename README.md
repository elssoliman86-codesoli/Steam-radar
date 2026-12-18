# STEAM RADAR

Steam and Epic Games discovery and price tracking: Discover (Top 50, Most Popular, Top Rated, Trending, Best Deals, Recently Discounted), a per-country Watchlist with target prices, automatic price checks, Telegram alerts, PWA, and an Android APK.

Epic Games Store: weekly free games (current and coming next), most popular, best deals, new releases, search, and the same per-country price tracking and alerts as Steam. Epic does not publish ratings or player counts, so those are not shown for Epic games.

Data comes from Steam's own store endpoints (prices per country, reviews, search) and Steam Charts (players online). Nothing is hard-coded. Epic has no public API: Steam Radar calls the same two unauthenticated endpoints the Epic website uses (free games feed and the storefront catalog query). They are unofficial and can change or block clients without notice; if that happens the Epic tab shows the error instead of stale data. If a source fails, the UI says so and prices older than a day are marked stale. SteamDB is linked for full price history; it is never scraped.

Egypt note: Steam has no EGP store. Prices in Egypt are in USD. You can set a target in EGP; it is compared using a live exchange rate.

## Android APK
Push to `main` (or run "Build Android APK" in the Actions tab). The APK appears under Releases and as a workflow artifact. It is debug-signed: allow "install unknown apps" to sideload. The app runs the Python engine on the phone and checks prices in the background (Android decides timing, about every 15 minutes at best).

## Web server
```
cd frontend && npm install && npm run build
cd ../backend && pip install -r requirements.txt
cp ../.env.example ../.env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir .
```
Open http://localhost:8000. For checks while your PC is off, host it on an always-on machine and set `APP_TOKEN`.

## Telegram
Create a bot with @BotFather, get your chat ID from @userinfobot, enter both in Settings, press Send test message.

## Tests
`cd backend && python -m unittest discover -s tests`

The UI is built with esbuild and the Tailwind compiler (`frontend/scripts/build.mjs`) instead of Vite.
