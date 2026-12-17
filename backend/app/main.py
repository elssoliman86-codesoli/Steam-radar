from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional
import os
import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlmodel import SQLModel, Field as DBField, Session, create_engine, select

DB_URL = os.getenv("DATABASE_URL", "sqlite:///./steam_radar.db")
engine = create_engine(DB_URL, connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {})
scheduler = AsyncIOScheduler()
STEAM = "https://store.steampowered.com"

class Watch(SQLModel, table=True):
    id: Optional[int] = DBField(default=None, primary_key=True)
    app_id: int = DBField(index=True)
    name: str
    header_image: str = ""
    country: str = "us"
    currency: str = "USD"
    target_minor: int
    current_minor: Optional[int] = None
    current_formatted: str = "Unavailable"
    last_checked: Optional[datetime] = None
    last_alert_price: Optional[int] = None
    active: bool = True
    created_at: datetime = DBField(default_factory=lambda: datetime.now(timezone.utc))

class WatchIn(BaseModel):
    app_id: int
    name: str
    header_image: str = ""
    country: str = Field(min_length=2, max_length=2)
    currency: str = Field(min_length=3, max_length=3)
    target_minor: int = Field(ge=0)

class TelegramSettings(BaseModel):
    bot_token: str
    chat_id: str

def steam_params(country: str):
    return {"cc": country.lower(), "l": "en"}

async def steam_get(path: str, params: dict):
    async with httpx.AsyncClient(timeout=18, headers={"User-Agent":"SteamRadar/1.0"}) as client:
        response = await client.get(f"{STEAM}/{path}", params=params)
        response.raise_for_status()
        return response.json()

async def app_details(app_id: int, country: str):
    data = await steam_get("api/appdetails", {**steam_params(country), "appids": app_id, "filters":"basic,price_overview,metacritic,platforms"})
    item = data.get(str(app_id), {})
    if not item.get("success"):
        return None
    return item.get("data", {})

async def send_telegram(text: str):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id":chat,"text":text,"parse_mode":"HTML","disable_web_page_preview":False})
        return r.is_success

async def check_watchlist():
    with Session(engine) as session:
        entries = session.exec(select(Watch).where(Watch.active == True)).all()
        for entry in entries:
            try:
                data = await app_details(entry.app_id, entry.country)
                if not data:
                    continue
                price = data.get("price_overview")
                if not price:
                    entry.current_minor = None
                    entry.current_formatted = "Free / unavailable"
                else:
                    current = int(price.get("final", 0))
                    entry.current_minor = current
                    entry.current_formatted = price.get("final_formatted", "Unavailable")
                    if current <= entry.target_minor and entry.last_alert_price != current:
                        msg = (f"🎮 <b>{entry.name}</b>
"
                               f"Country: {entry.country.upper()}
"
                               f"Now: <b>{entry.current_formatted}</b>
"
                               f"Target: {entry.target_minor / 100:.2f} {entry.currency}
"
                               f"https://store.steampowered.com/app/{entry.app_id}/")
                        await send_telegram(msg)
                        entry.last_alert_price = current
                    elif current > entry.target_minor:
                        entry.last_alert_price = None
                entry.last_checked = datetime.now(timezone.utc)
                session.add(entry)
            except Exception as exc:
                print(f"Price check failed for {entry.app_id}: {exc}")
        session.commit()

@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    minutes = max(10, int(os.getenv("CHECK_INTERVAL_MINUTES", "30")))
    scheduler.add_job(check_watchlist, "interval", minutes=minutes, id="price-watch", replace_existing=True)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)

app = FastAPI(title="Steam Radar API", version="1.0.0", lifespan=lifespan)
origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
app.add_middleware(CORSMiddleware, allow_origins=[origin, "http://127.0.0.1:5173"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

@app.get("/api/health")
def health():
    return {"status":"ok","service":"Steam Radar","time":datetime.now(timezone.utc).isoformat()}

@app.get("/api/countries")
def countries():
    # Steam storefront country codes and their regional currencies.
    return [
      {"code":"us","name":"United States","currency":"USD"},
      {"code":"eg","name":"Egypt","currency":"EGP"},
      {"code":"ua","name":"Ukraine","currency":"UAH"},
      {"code":"gb","name":"United Kingdom","currency":"GBP"},
      {"code":"de","name":"Germany","currency":"EUR"},
      {"code":"fr","name":"France","currency":"EUR"},
      {"code":"tr","name":"Türkiye","currency":"TRY"},
      {"code":"pl","name":"Poland","currency":"PLN"},
      {"code":"in","name":"India","currency":"INR"},
      {"code":"br","name":"Brazil","currency":"BRL"},
      {"code":"ca","name":"Canada","currency":"CAD"},
      {"code":"au","name":"Australia","currency":"AUD"},
      {"code":"jp","name":"Japan","currency":"JPY"},
      {"code":"sa","name":"Saudi Arabia","currency":"SAR"},
      {"code":"ae","name":"United Arab Emirates","currency":"AED"},
      {"code":"ar","name":"Argentina","currency":"ARS"},
      {"code":"cl","name":"Chile","currency":"CLP"},
      {"code":"co","name":"Colombia","currency":"COP"},
      {"code":"cr","name":"Costa Rica","currency":"CRC"},
      {"code":"hk","name":"Hong Kong","currency":"HKD"},
      {"code":"id","name":"Indonesia","currency":"IDR"},
      {"code":"il","name":"Israel","currency":"ILS"},
      {"code":"kr","name":"South Korea","currency":"KRW"},
      {"code":"kz","name":"Kazakhstan","currency":"KZT"},
      {"code":"kw","name":"Kuwait","currency":"KWD"},
      {"code":"my","name":"Malaysia","currency":"MYR"},
      {"code":"mx","name":"Mexico","currency":"MXN"},
      {"code":"nz","name":"New Zealand","currency":"NZD"},
      {"code":"no","name":"Norway","currency":"NOK"},
      {"code":"pe","name":"Peru","currency":"PEN"},
      {"code":"ph","name":"Philippines","currency":"PHP"},
      {"code":"qa","name":"Qatar","currency":"QAR"},
      {"code":"rs","name":"Serbia","currency":"RSD"},
      {"code":"sg","name":"Singapore","currency":"SGD"},
      {"code":"za","name":"South Africa","currency":"ZAR"},
      {"code":"ch","name":"Switzerland","currency":"CHF"},
      {"code":"th","name":"Thailand","currency":"THB"},
      {"code":"tw","name":"Taiwan","currency":"TWD"},
      {"code":"vn","name":"Vietnam","currency":"VND"}
    ]

@app.get("/api/search")
async def search_games(q: str = Query(min_length=2, max_length=80), country: str = "us"):
    try:
        data = await steam_get("api/storesearch", {**steam_params(country), "term":q, "l":"english", "cc":country, "count":20})
        return {"items":data.get("items", [])}
    except Exception as exc:
        raise HTTPException(502, f"Steam search unavailable: {exc}")


@app.get("/api/top-sellers")
async def top_sellers(country: str = "us"):
    """Live Steam storefront top-sellers feed; the source may return fewer than 50 entries."""
    try:
        data = await steam_get("api/featuredcategories", {**steam_params(country), "cc": country.lower()})
        category = data.get("top_sellers") or data.get("top-sellers") or {}
        items = category.get("items", []) if isinstance(category, dict) else []
        return {"items": items, "count": len(items), "source": "Steam Store top_sellers"}
    except Exception as exc:
        raise HTTPException(502, f"Steam top-sellers feed unavailable: {exc}")

@app.get("/api/games/{app_id}")
async def game_details(app_id: int, country: str = "us"):
    try:
        data = await app_details(app_id, country)
        if not data:
            raise HTTPException(404, "Game not found in Steam Store")
        return data
    except httpx.HTTPError:
        raise HTTPException(502, "Steam Store is temporarily unavailable")

@app.get("/api/games/{app_id}/price")
async def game_price(app_id: int, country: str = "us"):
    data = await app_details(app_id, country)
    if not data:
        raise HTTPException(404, "Game not found")
    return {"app_id":app_id,"name":data.get("name"),"country":country,"price":data.get("price_overview"),"currency":data.get("price_overview",{}).get("currency") if data.get("price_overview") else None}

@app.get("/api/watchlist")
def list_watchlist():
    with Session(engine) as session:
        return session.exec(select(Watch).order_by(Watch.created_at.desc())).all()

@app.post("/api/watchlist", status_code=201)
def add_watch(item: WatchIn):
    with Session(engine) as session:
        duplicate = session.exec(select(Watch).where(Watch.app_id==item.app_id, Watch.country==item.country.lower(), Watch.target_minor==item.target_minor)).first()
        if duplicate:
            raise HTTPException(409, "This game and target are already monitored")
        payload = item.model_dump()
        payload["country"] = item.country.lower()
        watch = Watch(**payload, active=True)
        session.add(watch); session.commit(); session.refresh(watch)
        return watch

@app.patch("/api/watchlist/{watch_id}")
def update_watch(watch_id: int, target_minor: int = Query(ge=0), active: bool = True):
    with Session(engine) as session:
        item = session.get(Watch, watch_id)
        if not item: raise HTTPException(404, "Watch entry not found")
        item.target_minor, item.active = target_minor, active
        session.add(item); session.commit(); session.refresh(item)
        return item

@app.delete("/api/watchlist/{watch_id}")
def delete_watch(watch_id: int):
    with Session(engine) as session:
        item = session.get(Watch, watch_id)
        if not item: raise HTTPException(404, "Watch entry not found")
        session.delete(item); session.commit()
        return {"deleted":True}

@app.post("/api/monitor/run")
async def run_monitor():
    await check_watchlist()
    return {"ok":True}

@app.post("/api/notifications/telegram/test")
async def telegram_test(settings: TelegramSettings):
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://api.telegram.org/bot{settings.bot_token}/sendMessage", json={"chat_id":settings.chat_id,"text":"Steam Radar connection successful."})
        if not r.is_success: raise HTTPException(400, "Telegram rejected the message. Check bot token and chat ID.")
    return {"ok":True}
