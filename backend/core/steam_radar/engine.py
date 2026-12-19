"""Catalog refresh + price monitoring. Pure logic over DB and a Steam client."""
import json
import logging
import math
import threading

from urllib.parse import quote

from . import notify
from .db import EPIC_BASE_ID, now
from .epic import Epic
from .library import Library
from .steam import SourceError

log = logging.getLogger("steam_radar")

CATALOG_TTL = 6 * 3600
FX_TTL = 12 * 3600
LISTS = {
    # list name -> (search filters, pages of 100)
    "popular": ({"filter": "globaltopsellers"}, 2),
    "top_rated": ({"sort_by": "Reviews_DESC"}, 2),
    "trending": ({"filter": "popularnew"}, 1),
    "deals": ({"specials": 1}, 3),
    "steam_free": ({"specials": 1, "maxprice": "free"}, 1),   # paid games that are 100% off right now
}


EPIC_LISTS = {   # list -> (search variables, pages of 40)
    "epic_popular": ({"sortBy": "relevancy", "sortDir": "DESC"}, 2),
    "epic_deals": ({"onSale": True, "sortBy": "relevancy", "sortDir": "DESC"}, 3),
    "epic_new": ({"sortBy": "releaseDate", "sortDir": "DESC"}, 3),
}


def store_url(store, appid, slug, name, country):
    if store == "epic":
        if slug:
            return "https://store.epicgames.com/en-US/p/%s" % slug
        return "https://store.epicgames.com/en-US/browse?q=%s" % quote(name or "")
    return "https://store.steampowered.com/app/%d/?cc=%s" % (appid, country.lower())


def wilson(percent, n, z=1.96):
    """Lower bound of the positive-review ratio: few reviews => low confidence."""
    if not n or percent is None:
        return 0.0
    p = percent / 100
    d = 1 + z * z / n
    return (p + z * z / (2 * n) - z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / d


class Engine:
    def __init__(self, db, steam, telegram=notify.send_telegram, env=None, device=False, epic=None):
        self.db, self.steam, self.telegram = db, steam, telegram
        self.epic = epic or (Epic(steam.http) if hasattr(steam, "http") else None)
        self.env = env or {}
        self.device = device          # True inside the APK: queue native notifications
        self.webpush = None           # set by the FastAPI server when available
        self._check_lock = threading.Lock()
        self._deliver_lock = threading.Lock()   # two overlapping deliveries would double-send an alert
        self._refreshing = {}
        self._state_lock = threading.Lock()
        self.library = Library(self)

    # ---------- shared writes
    def upsert_game(self, c, g):
        c.execute("""INSERT INTO games(appid,name,image,review_percent,review_count,release_date,release_ts,
            store,external,slug,developer,updated_at)
          VALUES (:appid,:name,:image,:review_percent,:review_count,:release_date,:release_ts,
            :store,:external,:slug,:developer,:t)
          ON CONFLICT(appid) DO UPDATE SET name=excluded.name,
            image=COALESCE(excluded.image,games.image),
            review_percent=COALESCE(excluded.review_percent,games.review_percent),
            review_count=COALESCE(excluded.review_count,games.review_count),
            release_date=COALESCE(excluded.release_date,games.release_date),
            release_ts=COALESCE(excluded.release_ts,games.release_ts),
            slug=COALESCE(excluded.slug,games.slug), developer=COALESCE(excluded.developer,games.developer),
            updated_at=excluded.updated_at""",
                  dict({"image": None, "review_percent": None, "review_count": None, "release_date": None,
                        "release_ts": None, "store": "steam", "external": None, "slug": None, "developer": None},
                       **g, t=now()))

    def epic_appid(self, c, external):
        """Stable integer id for an Epic offer, in the same id space as Steam appids."""
        c.execute("INSERT OR IGNORE INTO epic_ids(external) VALUES (?)", (external,))
        return EPIC_BASE_ID + c.execute("SELECT id FROM epic_ids WHERE external=?", (external,)).fetchone()["id"]

    def save_epic_row(self, c, r, country):
        """Store an Epic row (game + price) and return its appid."""
        appid = self.epic_appid(c, r["external"])
        self.upsert_game(c, {"appid": appid, "name": r["name"], "image": r["image"], "release_date": r["release_date"],
                             "release_ts": r["release_ts"], "store": "epic", "external": r["external"],
                             "slug": r["slug"], "developer": r["developer"]})
        if r["description"]:
            c.execute("UPDATE games SET details_json=?, details_at=? WHERE appid=?", (json.dumps({
                "name": r["name"], "description": r["description"], "developers": [r["developer"]] if r["developer"] else [],
                "genres": [], "release_date": r["release_date"], "is_free": False, "metacritic": None}), now(), appid))
        self.save_price(c, appid, country, r["price"])
        return appid

    def save_price(self, c, appid, country, p):
        t = now()
        old = c.execute("SELECT * FROM prices WHERE appid=? AND country=?", (appid, country)).fetchone()
        if p is None:
            c.execute("""INSERT INTO prices(appid,country,updated_at) VALUES (?,?,?)
              ON CONFLICT(appid,country) DO UPDATE SET currency=NULL,final=NULL,initial=NULL,
              discount=0,discount_since=NULL,updated_at=excluded.updated_at""", (appid, country, t))
            return
        since = None
        if p["discount"] > 0:
            same = old and old["discount"] == p["discount"] and old["discount_since"]
            since = old["discount_since"] if same else t
        c.execute("""INSERT INTO prices(appid,country,currency,final,initial,discount,discount_since,updated_at)
          VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(appid,country) DO UPDATE SET currency=excluded.currency,
          final=excluded.final, initial=excluded.initial, discount=excluded.discount,
          discount_since=excluded.discount_since, updated_at=excluded.updated_at""",
                  (appid, country, p["currency"], p["final"], p["initial"], p["discount"], since, t))
        last = c.execute("""SELECT final,currency FROM price_history WHERE appid=? AND country=?
          ORDER BY id DESC LIMIT 1""", (appid, country)).fetchone()
        if not last or last["final"] != p["final"] or last["currency"] != p["currency"]:
            c.execute("""INSERT INTO price_history(appid,country,currency,final,initial,discount,recorded_at)
              VALUES (?,?,?,?,?,?,?)""", (appid, country, p["currency"], p["final"], p["initial"], p["discount"], t))

    # ---------- FX
    def rates(self):
        row = self.db.one("SELECT MIN(updated_at) AS t FROM fx_rates")
        if not row["t"] or now() - row["t"] > FX_TTL:
            if now() - int(self.db.setting("fx_attempt", 0)) > 300:
                self.db.set_setting("fx_attempt", now())
                try:
                    fresh = self.steam.fx()
                    with self.db.tx() as c:
                        c.executemany("""INSERT INTO fx_rates VALUES (?,?,?) ON CONFLICT(currency)
                          DO UPDATE SET per_usd=excluded.per_usd, updated_at=excluded.updated_at""",
                                      [(k, float(v), now()) for k, v in fresh.items()])
                except SourceError as e:
                    log.warning("fx: %s", e)
        # rates older than 3 days are not trustworthy enough to trigger alerts
        return {r["currency"]: r["per_usd"] for r in
                self.db.all("SELECT * FROM fx_rates WHERE updated_at > ?", now() - 3 * 86400)}

    # ---------- catalog
    def steam_currency(self, country):
        row = self.db.one("SELECT steam_currency FROM countries WHERE code=?", country)
        if row["steam_currency"]:
            return row["steam_currency"]
        # any well-known paid game that is on sale worldwide reveals the store's currency
        probes = [1091500, 1245620, 1086940, 292030, 271590]
        found = self.steam.prices(probes, country)
        p = next((found[a] for a in probes if found.get(a)), None)
        if not p:
            raise SourceError("could not determine Steam's currency for %s" % country)
        self.db.run("UPDATE countries SET steam_currency=? WHERE code=?", p["currency"], country)
        return p["currency"]

    def refresh_catalog(self, country):
        currency = self.steam_currency(country)
        errors = []
        for name, (filters, pages) in LISTS.items():
            try:
                rows = []
                for page in range(pages):
                    rows += self.steam.search(country, start=page * 100, **filters)
            except SourceError as e:
                errors.append("%s: %s" % (name, e))
                continue
            with self.db.tx() as c:
                c.execute("DELETE FROM list_items WHERE list=? AND country=?", (name, country))
                seen = set()
                for r in rows:
                    if r["appid"] in seen:
                        continue
                    seen.add(r["appid"])
                    self.upsert_game(c, {k: r[k] for k in ("appid", "name", "image", "review_percent",
                                         "review_count", "release_date", "release_ts")})
                    self.save_price(c, r["appid"], country, None if r["final"] is None else
                                    {"currency": currency, "final": r["final"],
                                     "initial": r["initial"], "discount": r["discount"]})
                    c.execute("INSERT INTO list_items VALUES (?,?,?,?,?)",
                              (name, country, r["appid"], len(seen), now()))
        try:
            top = self.steam.concurrent()
            with self.db.tx() as c:
                c.execute("UPDATE games SET players=NULL")
                c.executemany("UPDATE games SET players=? WHERE appid=?", [(n, a) for a, n in top])
        except SourceError as e:
            errors.append("player counts: %s" % e)
        self.db.set_setting("catalog_error:" + country, "; ".join(errors))
        if len(errors) < len(LISTS):
            self.db.set_setting("catalog_at:" + country, now())
        self.db.set_setting("catalog_try:" + country, now())

    def refresh_epic(self, country):
        errors, stored = [], 0
        lists = {}
        try:
            free = self.epic.free(country)
            free.sort(key=lambda r: (min(f[0] for f in r["free"]) != "now", min((f[2] or 0) for f in r["free"])))
            lists["epic_free"] = free
        except SourceError as e:
            errors.append("free games: %s" % e)
        for name, (variables, pages) in EPIC_LISTS.items():
            try:
                lists[name] = self.epic.browse(country, pages=pages, **variables)
            except SourceError as e:
                errors.append("%s: %s" % (name.replace("epic_", ""), e))
        # the free-games feed is written last: it is the authority on what is free this very moment
        for name, rows in sorted(lists.items(), key=lambda kv: kv[0] == "epic_free"):
            with self.db.tx() as c:
                c.execute("DELETE FROM list_items WHERE list=? AND country=?", (name, country))
                if name == "epic_free":
                    c.execute("DELETE FROM promotions WHERE country=?", (country,))
                seen = set()
                for r in rows:
                    appid = self.save_epic_row(c, r, country)
                    if appid in seen:
                        continue
                    seen.add(appid)
                    c.execute("INSERT INTO list_items VALUES (?,?,?,?,?)", (name, country, appid, len(seen), now()))
                    if name == "epic_free":
                        for kind, start, end in r["free"]:
                            c.execute("""INSERT OR REPLACE INTO promotions(appid,country,kind,starts_at,ends_at,fetched_at)
                              VALUES (?,?,?,?,?,?)""", (appid, country, kind, start, end, now()))
            stored += 1
        self.db.set_setting("epic_error:" + country, "; ".join(errors))
        if stored:
            self.db.set_setting("epic_at:" + country, now())
        self.db.set_setting("epic_try:" + country, now())

    def catalog_state(self, store, country):
        """(refreshed_at, last_attempt_at, error) for a store's catalog in a country."""
        pre = "epic_" if store == "epic" else "catalog_"
        tried = "epic_try:" if store == "epic" else "catalog_try:"
        err = "epic_error:" if store == "epic" else "catalog_error:"
        return (int(self.db.setting(pre + "at:" + country, 0)), int(self.db.setting(tried + country, 0)),
                self.db.setting(err + country) or None)

    def ensure_catalog(self, country, force=False, store="steam"):
        """Start a background refresh when data is stale. Never blocks the caller."""
        at, tried, _ = self.catalog_state(store, country)
        due = force or (now() - at > CATALOG_TTL and now() - tried > 300)
        key = (store, country)
        with self._state_lock:
            t = self._refreshing.get(key)
            if t and t.is_alive():
                return True
            if not due:
                return False

            def work():
                try:
                    (self.refresh_epic if store == "epic" else self.refresh_catalog)(country)
                except Exception as e:
                    log.warning("catalog %s %s: %s", store, country, e)
                    self.db.set_setting(("epic_error:" if store == "epic" else "catalog_error:") + country, str(e))
                    self.db.set_setting(("epic_try:" if store == "epic" else "catalog_try:") + country, now())

            t = threading.Thread(target=work, daemon=True)
            self._refreshing[key] = t
            t.start()
            return True

    # ---------- monitoring
    def interval_minutes(self):
        return int(self.db.setting("check_interval_minutes", self.env.get("CHECK_INTERVAL_MINUTES") or 60))

    def check_if_due(self):
        if now() - int(self.db.setting("last_check", 0)) >= self.interval_minutes() * 60 - 30:
            n = self.check_all()
        else:
            n = 0
        try:   # library sync and free-game claims never get in the way of price alerts
            self.library.tick()
        except Exception as e:
            log.warning("library: %s", e)
        self.deliver()
        return n

    def live_steam_prices(self, appids, country):
        """Steam prices right now. When a price is 100% off, Steam's price API can leave the game out entirely,
        so a game with no price is looked up again in Steam's own list of games that are free to keep."""
        out = self.steam.prices(appids, country)
        missing = {a for a in appids if not out.get(a)}
        if missing:
            try:
                rows = self.steam.search(country, count=100, specials=1, maxprice="free")
                currency = self.steam_currency(country)
            except SourceError:
                rows, currency = [], None
            for r in rows:
                if r["appid"] in missing and r["final"] == 0 and r["initial"] and r["discount"] == 100:
                    out[r["appid"]] = {"currency": currency, "final": 0, "initial": r["initial"], "discount": 100}
        return out

    def home_country(self):
        return self.db.setting("home_country", "EG")

    def queue_notification(self, title, body, url, appid=0, country=None):
        """Put a message on every active channel (in-app, device, Telegram, Web Push)."""
        country = country or self.home_country()
        with self.db.tx() as c:
            for ch in self.channels():
                c.execute("""INSERT INTO notifications(watch_id,appid,country,channel,title,body,url,price,created_at)
                  VALUES (NULL,?,?,?,?,?,?,NULL,?)""", (appid, country, ch, title, body, url, now()))

    def check_all(self):
        with self._check_lock:
            watches = self.db.all("""SELECT w.id, w.appid, w.country, g.store, g.external FROM watchlist w
              JOIN games g ON g.appid=w.appid""")
            by_group = {}
            for w in watches:
                by_group.setdefault((w["store"], w["country"]), []).append(w)
            rates = self.rates() if watches else {}
            created = 0
            for (store, country), group in by_group.items():
                try:
                    if store == "epic":
                        offers = {w["appid"]: tuple(w["external"].split(":", 1)) for w in group if w["external"]}
                        prices = self.epic.offer_prices(offers, country)
                    else:
                        prices = self.live_steam_prices(sorted({w["appid"] for w in group}), country)
                except SourceError as e:
                    with self.db.tx() as c:
                        c.executemany("UPDATE watchlist SET error=? WHERE id=?", [(str(e), w["id"]) for w in group])
                    continue
                for w in group:
                    created += self._evaluate(w["id"], prices, rates)
            self.db.set_setting("last_check", now())
        self.deliver()
        return created

    def _evaluate(self, watch_id, prices, rates):
        with self.db.tx() as c:
            c.execute("BEGIN IMMEDIATE")
            w = c.execute("""SELECT w.*, g.name, g.store, g.slug, co.name AS country_name FROM watchlist w
              JOIN games g ON g.appid=w.appid JOIN countries co ON co.code=w.country
              WHERE w.id=?""", (watch_id,)).fetchone()
            if not w:  # deleted while we were fetching
                return 0
            if w["appid"] not in prices:
                c.execute("UPDATE watchlist SET error=? WHERE id=?", ("The store returned no data for this game", w["id"]))
                return 0
            p = prices[w["appid"]]
            self.save_price(c, w["appid"], w["country"], p)
            if p is None:
                c.execute("UPDATE watchlist SET error=?, checked_at=? WHERE id=?",
                          ("No price available in this country", now(), w["id"]))
                return 0
            price, cur, old = p["final"], p["currency"], w["last_seen_price"]
            if w["currency"] and w["currency"] != cur:
                old = None  # Steam changed the store currency: not comparable
            alert_price, headline, error = w["last_alert_price"], None, None
            if w["mode"] == "any_drop":
                if old is not None and price < old:
                    headline = "The price has dropped!"
            else:
                value = convert(price / 100, cur, w["target_currency"], rates)
                if value is None:
                    error = "Exchange rate unavailable; target not evaluated"
                elif value <= w["target"] + 1e-9:
                    if alert_price is None or price < alert_price:
                        headline, alert_price = "Your target price has been reached!", price
                else:
                    # re-arm only once clearly above target, so FX noise can't repeat an alert
                    margin = 1.0 if cur == w["target_currency"] else 1.03
                    if value > w["target"] * margin:
                        alert_price = None
            c.execute("""UPDATE watchlist SET last_seen_price=?, last_alert_price=?, currency=?,
              added_price=COALESCE(added_price,?), checked_at=?, error=? WHERE id=?""",
                      (price, alert_price, cur, price, now(), error, w["id"]))
            if not headline:
                return 0
            before = old if old is not None and old > price else p["initial"]
            lines = [w["name"], "Price: " + describe(price, cur, w["target_currency"], rates)]
            if before and before > price:
                lines.append("Was: %s (-%d%%)" % (fmt(before / 100, cur), round(100 * (1 - price / before))))
            if w["mode"] == "target":
                lines.append("Target: " + fmt(w["target"], w["target_currency"]))
            lines += ["Country: " + w["country_name"], "", headline]
            url = store_url(w["store"], w["appid"], w["slug"], w["name"], w["country"])
            for ch in self.channels():
                c.execute("""INSERT INTO notifications(watch_id,appid,country,channel,title,body,url,price,created_at)
                  VALUES (?,?,?,?,?,?,?,?,?)""", (w["id"], w["appid"], w["country"], ch,
                          "STEAM RADAR ALERT", "\n".join(lines), url, price, now()))
            return 1

    # ---------- delivery
    def telegram_config(self):
        token = self.db.setting("telegram_token") or self.env.get("TELEGRAM_BOT_TOKEN")
        chat = self.db.setting("telegram_chat_id") or self.env.get("TELEGRAM_CHAT_ID")
        return (token, chat) if token and chat else None

    def channels(self):
        out = ["app"]
        if self.device:
            out.append("device")
        if self.telegram_config():
            out.append("telegram")
        if self.webpush:
            out.append("webpush")
        return out

    def deliver(self):
        with self._deliver_lock:
            self._deliver()

    def _deliver(self):
        self.db.run("UPDATE notifications SET status='sent', sent_at=? WHERE channel='app' AND status='pending'", now())
        rows = self.db.all("""SELECT * FROM notifications WHERE channel IN ('telegram','webpush')
          AND status='pending' AND attempts < 8""")
        for n in rows:
            try:
                if n["channel"] == "telegram":
                    cfg = self.telegram_config()
                    if not cfg:
                        raise SourceError("Telegram is not configured")
                    self.telegram(cfg[0], cfg[1], "%s\n\n%s\n%s" % (n["title"], n["body"], n["url"]))
                elif self.webpush:
                    self.webpush(n)
                self.db.run("UPDATE notifications SET status='sent', sent_at=?, error=NULL WHERE id=?", now(), n["id"])
            except Exception as e:
                self.db.run("""UPDATE notifications SET attempts=attempts+1, error=?,
                  status=CASE WHEN attempts+1 >= 8 THEN 'failed' ELSE 'pending' END WHERE id=?""", str(e), n["id"])

    def take_device_notifications(self):
        with self.db.tx() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT id,title,body,url FROM notifications WHERE channel='device' AND status='pending'")]
            c.executemany("UPDATE notifications SET status='sent', sent_at=? WHERE id=?", [(now(), r["id"]) for r in rows])
        return rows


def convert(amount, src, dst, rates):
    if src == dst:
        return amount
    if src in rates and dst in rates:
        return amount / rates[src] * rates[dst]
    return None


def fmt(amount, currency):
    return "{:,.2f} {}".format(amount, currency)


def describe(cents, currency, other, rates):
    s = fmt(cents / 100, currency)
    if other and other != currency:
        v = convert(cents / 100, currency, other, rates)
        if v is not None:
            s += " (≈ %s)" % fmt(v, other)
    return s
