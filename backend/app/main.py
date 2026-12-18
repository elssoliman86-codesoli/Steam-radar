"""FastAPI server: serves the API + built UI and runs the periodic price check."""
import base64
import json
import logging
import os
import secrets
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from apscheduler.schedulers.background import BackgroundScheduler
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend" / "core"))
load_dotenv(ROOT / ".env")

from steam_radar.api import Api  # noqa: E402
from steam_radar.db import DB, now  # noqa: E402
from steam_radar.engine import Engine  # noqa: E402
from steam_radar.steam import Steam  # noqa: E402

logging.basicConfig(level=logging.INFO)
data_dir = Path(os.getenv("DATA_DIR") or ROOT / "data")
data_dir.mkdir(parents=True, exist_ok=True)
db = DB(data_dir / "steam_radar.db")
engine = Engine(db, Steam(), env=dict(os.environ))
scheduler = BackgroundScheduler(timezone="UTC")
TOKEN = os.getenv("APP_TOKEN", "")


def schedule():
    scheduler.add_job(engine.check_all, "interval", minutes=engine.interval_minutes(),
                      id="price-check", replace_existing=True, max_instances=1, coalesce=True)


api = Api(engine, on_interval_change=schedule)
vapid_public = None
try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from pywebpush import WebPushException, webpush

    def b64(raw):
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    private = db.setting("vapid_private")
    if not private:
        n = ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value
        private = b64(n.to_bytes(32, "big"))
        db.set_setting("vapid_private", private)
    raw = base64.urlsafe_b64decode(private + "=" * (-len(private) % 4))
    vapid_public = b64(ec.derive_private_key(int.from_bytes(raw, "big"), ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))

    def send_push(n):
        failures = []
        for s in db.all("SELECT * FROM push_subscriptions"):
            try:
                webpush(json.loads(s["subscription"]),
                        json.dumps({"title": n["title"], "body": n["body"], "url": n["url"]}),
                        vapid_private_key=private, timeout=15,
                        vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "mailto:admin@example.com")})
            except WebPushException as e:
                if e.response is not None and e.response.status_code in (404, 410):
                    db.run("DELETE FROM push_subscriptions WHERE endpoint=?", s["endpoint"])
                else:
                    failures.append(str(e))
        if failures:
            raise RuntimeError("; ".join(failures))

    engine.webpush = send_push
except ImportError:
    logging.info("pywebpush not installed: Web Push disabled")


@asynccontextmanager
async def lifespan(app):
    schedule()
    scheduler.add_job(engine.deliver, "interval", minutes=5, id="retry", max_instances=1)
    scheduler.add_job(engine.check_all, "date", run_date=datetime.now().astimezone(), id="startup")
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="STEAM RADAR", lifespan=lifespan)


@app.middleware("http")
async def auth(request: Request, call_next):
    if TOKEN and request.url.path.startswith("/api/"):
        given = request.cookies.get("sr_token", "")
        if not secrets.compare_digest(given.encode(), TOKEN.encode()):
            return JSONResponse({"error": "Unauthorised. Open /auth?t=<APP_TOKEN> once."}, 401)
    return await call_next(request)


@app.get("/auth")
def sign_in(t: str = ""):
    if TOKEN and not secrets.compare_digest(t.encode(), TOKEN.encode()):
        return JSONResponse({"error": "Unauthorised"}, 401)
    r = RedirectResponse("/")
    r.set_cookie("sr_token", t, httponly=True, samesite="strict", max_age=365 * 86400)
    return r


@app.get("/api/push/key")
def push_key():
    return {"key": vapid_public}


@app.post("/api/push/subscribe")
async def push_subscribe(request: Request):
    sub = await request.json()
    endpoint = sub.get("endpoint", "") if isinstance(sub, dict) else ""
    if not endpoint.startswith("https://"):
        return JSONResponse({"error": "Invalid subscription"}, 400)
    db.run("INSERT OR REPLACE INTO push_subscriptions VALUES (?,?,?)", endpoint, json.dumps(sub), now())
    return {"ok": True}


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
async def api_route(path: str, request: Request):
    body = {}
    raw = await request.body()
    if raw:
        try:
            body = json.loads(raw)
        except ValueError:
            return JSONResponse({"error": "Invalid JSON"}, 400)
    status, data = await run_in_threadpool(
        api.dispatch, request.method, "/api/" + path, dict(request.query_params), body)
    return JSONResponse(data, status)


dist = ROOT / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="ui")
