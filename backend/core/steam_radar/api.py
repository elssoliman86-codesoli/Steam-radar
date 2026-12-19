"""HTTP-framework-independent API. FastAPI (server) and the stdlib server (APK) both call dispatch()."""
import json
import re
import threading

from .db import EPIC_BASE_ID, now
from .engine import convert, wilson
from .library import NotAllowed
from .steam import SourceError

PAGE = 24
STALE_AFTER = 24 * 3600


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Api:
    def __init__(self, engine, on_interval_change=lambda: None):
        self.e, self.db = engine, engine.db
        self._search_cache = {}
        self.on_interval_change = on_interval_change

    def dispatch(self, method, path, query, body):
        routes = [
            ("GET", r"/api/countries", self.countries),
            ("GET", r"/api/games", self.games),
            ("GET", r"/api/games/(\d+)", self.game),
            ("POST", r"/api/games/(\d+)/claim", self.game_claim),
            ("PUT", r"/api/games/(\d+)/auto-add", self.game_auto_add),
            ("GET", r"/api/status", self.status),
            ("POST", r"/api/refresh", self.refresh),
            ("GET", r"/api/watchlist", self.watchlist),
            ("POST", r"/api/watchlist", self.watch_add),
            ("PATCH", r"/api/watchlist/(\d+)", self.watch_edit),
            ("DELETE", r"/api/watchlist/(\d+)", self.watch_delete),
            ("GET", r"/api/settings", self.settings),
            ("PUT", r"/api/settings", self.settings_save),
            ("POST", r"/api/telegram/test", self.telegram_test),
            ("GET", r"/api/notifications", self.notifications),
            ("GET", r"/api/accounts", self.accounts),
            ("DELETE", r"/api/accounts/(steam|epic)", self.account_delete),
            ("POST", r"/api/accounts/(steam|epic)/sync", self.account_sync),
            ("PUT", r"/api/accounts/(steam|epic)", self.account_save),
            ("GET", r"/api/library", self.library),
        ]
        for m, pattern, fn in routes:
            match = re.fullmatch(pattern, path)
            if match and m == method:
                try:
                    return 200, fn(query, body or {}, *[int(g) if g.isdigit() else g for g in match.groups()])
                except ApiError as ex:
                    return ex.status, {"error": ex.message}
                except SourceError as ex:
                    return 502, {"error": str(ex)}
        return 404, {"error": "Not found"}

    @staticmethod
    def _store(q):
        store = q.get("store") or "steam"
        if store not in ("steam", "epic"):
            raise ApiError(400, "Unknown store")
        return store

    def _country(self, code, remember=False):
        code = str(code or "EG").upper()
        row = self.db.one("SELECT * FROM countries WHERE code=?", code)
        if not row:
            raise ApiError(400, "Unsupported country")
        if remember and self.db.setting("home_country") != code:
            self.db.set_setting("home_country", code)   # background claiming uses the country the user browses in
        return row

    def countries(self, q, b):
        return {"countries": self.db.all("SELECT * FROM countries"), "rates": self.e.rates()}

    def status(self, q, b):
        c = self._country(q.get("country"), remember=bool(q.get("country")))["code"]
        store = self._store(q)
        running = self.e.ensure_catalog(c, store=store)
        at, _, err = self.e.catalog_state(store, c)
        return {"refreshing": running, "catalog_at": at or None, "error": err,
                "last_check": int(self.db.setting("last_check", 0)) or None,
                "now": now(), "stale_after": STALE_AFTER}

    def refresh(self, q, b):
        c = self._country(b.get("country"))["code"]
        store = self._store(b)
        last = self.e.catalog_state(store, c)[1]
        self.e.ensure_catalog(c, force=now() - last > 60, store=store)
        if self.db.one("SELECT 1 FROM watchlist LIMIT 1") and now() - int(self.db.setting("last_check", 0)) > 60:
            threading.Thread(target=self.e.check_all, daemon=True).start()
        return {"ok": True}

    SELECT = """SELECT g.appid,g.name,g.image,g.review_percent,g.review_count,g.release_date,g.release_ts,g.players,
      g.store,g.slug,g.developer,
      p.currency,p.final,p.initial,p.discount,p.discount_since,p.updated_at AS price_at,
      (SELECT MIN(h.final) FROM price_history h WHERE h.appid=g.appid AND h.country=:country AND h.currency=p.currency) AS lowest,
      fr.kind AS free_kind, fr.starts_at AS free_start, fr.ends_at AS free_end,
      EXISTS(SELECT 1 FROM library l WHERE l.store=g.store AND l.source!='skip' AND (l.appid=g.appid OR
        (g.store='epic' AND g.external IS NOT NULL AND substr(l.item_id,1,instr(l.item_id,':'))=substr(g.external,1,instr(g.external,':'))))) AS owned,
      EXISTS(SELECT 1 FROM auto_add a WHERE a.appid=g.appid) AS auto_add
      FROM games g LEFT JOIN prices p ON p.appid=g.appid AND p.country=:country
      LEFT JOIN promotions fr ON fr.appid=g.appid AND fr.country=:country AND fr.ends_at > :now
        AND fr.kind=(SELECT MIN(kind) FROM promotions x WHERE x.appid=g.appid AND x.country=:country AND x.ends_at > :now)"""

    def _fetch_games(self, ids, country):
        if not ids:
            return []
        with self.db.tx() as c:
            sql = self.SELECT + " WHERE g.appid IN (%s)" % ",".join(str(int(i)) for i in ids)
            rows = [dict(r) for r in c.execute(sql, {"country": country, "now": now()})]
        for r in rows:
            r["owned"], r["auto_add"] = bool(r["owned"]), bool(r["auto_add"])
        return rows

    def games(self, q, b):
        country = self._country(q.get("country"), remember=bool(q.get("country")))["code"]
        section = q.get("section", "popular")
        page = max(0, int(q.get("page", 0) or 0))
        term = (q.get("q") or "").strip()
        store = self._store(q)
        if section.startswith("epic_"):
            store = "epic"
        self.e.ensure_catalog(country, store=store)
        positions = {}
        if term and store == "epic":
            if not self.e.epic:
                raise ApiError(502, "Epic Games support is not available")
            rows = self._cached(("epic", country, term.lower()), lambda: self.e.epic.search(country, term))
            with self.db.tx() as c:
                for i, r in enumerate(rows):
                    positions.setdefault(self.e.save_epic_row(c, r, country), i)
        elif term:
            rows = self._cached(("steam", country, term.lower()), lambda: self.e.steam.search(country, count=50, term=term))
            currency = self.e.steam_currency(country)
            with self.db.tx() as c:
                for i, r in enumerate(rows):
                    self.e.upsert_game(c, {k: r[k] for k in ("appid", "name", "image", "review_percent",
                                           "review_count", "release_date", "release_ts")})
                    self.e.save_price(c, r["appid"], country, None if r["final"] is None else
                                      {"currency": currency, "final": r["final"], "initial": r["initial"], "discount": r["discount"]})
                    positions.setdefault(r["appid"], i)
        else:
            source = {"popular": ["popular"], "top_rated": ["top_rated"], "trending": ["trending"],
                      "deals": ["deals"], "recent": ["deals"], "top50": ["popular", "top_rated", "trending", "deals"],
                      "epic_free": ["epic_free"], "epic_popular": ["epic_popular"], "epic_deals": ["epic_deals"],
                      "epic_new": ["epic_new"], "steam_free": ["steam_free"]}
            if section not in source:
                raise ApiError(400, "Unknown section")
            sql = "SELECT appid, MIN(position) AS pos FROM list_items WHERE country=? AND list IN (%s)" % ",".join("?" * len(source[section]))
            for r in self.db.all(sql + " GROUP BY appid", country, *source[section]):
                positions[r["appid"]] = r["pos"]
        games = self._fetch_games(list(positions), country)
        games.sort(key=lambda g: positions[g["appid"]])

        def popularity(g):
            return (g["players"] or 0, g["review_count"] or 0)

        def rating(g):
            return wilson(g["review_percent"], g["review_count"])

        def savings(g):
            return (g["initial"] or 0) - (g["final"] or 0)

        if not term:
            if section == "popular":
                games.sort(key=lambda g: (-(g["players"] or 0), positions[g["appid"]]))
            elif section == "top_rated":
                games.sort(key=rating, reverse=True)
            elif section == "deals":
                games = [g for g in games if g["discount"]]
                games.sort(key=lambda g: (g["discount"], savings(g)), reverse=True)
            elif section == "steam_free":
                games = [g for g in games if g["final"] == 0 and (g["initial"] or 0) > 0 and g["discount"] == 100]
            elif section == "epic_free":
                games = [g for g in games if g["free_kind"]]
                games.sort(key=lambda g: (g["free_kind"] != "now", g["free_end"] or 0))
            elif section == "epic_deals":
                games = [g for g in games if g["discount"]]
                games.sort(key=lambda g: (g["discount"], savings(g)), reverse=True)
            elif section == "epic_new":
                games = [g for g in games if g["release_ts"] and g["release_ts"] <= now()]
                games.sort(key=lambda g: g["release_ts"], reverse=True)
            elif section == "recent":
                games = [g for g in games if g["discount"]]
                games.sort(key=lambda g: (-(g["discount_since"] or 0), positions[g["appid"]]))
            elif section == "top50":
                games = [g for g in games if g["review_count"]]
                max_p = max([g["players"] or 0 for g in games] + [1])
                max_r = max([g["review_count"] for g in games] + [1])
                import math

                def score(g):
                    return (0.40 * math.log1p(g["players"] or 0) / math.log1p(max_p)
                            + 0.35 * rating(g) + 0.25 * math.log1p(g["review_count"]) / math.log1p(max_r))
                games = sorted(games, key=score, reverse=True)[:50]
                mode = q.get("mode", "overall")
                if mode == "popular":
                    games.sort(key=lambda g: g["review_count"], reverse=True)
                elif mode == "rated":
                    games.sort(key=rating, reverse=True)
                elif mode == "played":
                    games.sort(key=popularity, reverse=True)
                elif mode == "deals":
                    games.sort(key=lambda g: (g["discount"] or 0, savings(g)), reverse=True)
        sorts = {
            "popularity": (popularity, True), "rating": (rating, True),
            "price": (lambda g: (g["final"] is None, g["final"] or 0), False),
            "discount": (lambda g: (g["discount"] or 0, savings(g)), True),
            "release": (lambda g: g["release_ts"] or 0, True),
        }
        if q.get("sort") in sorts:
            key, rev = sorts[q["sort"]]
            games.sort(key=key, reverse=rev)
        if q.get("on_sale") == "1":
            games = [g for g in games if g["discount"]]
        if q.get("min_rating"):
            games = [g for g in games if (g["review_percent"] or 0) >= int(q["min_rating"])]
        return {"items": games[page * PAGE:(page + 1) * PAGE], "total": len(games), "page": page,
                "has_more": (page + 1) * PAGE < len(games)}

    def _cached(self, key, fn, ttl=300):
        """Tiny in-memory cache so repeated searches don't hit the stores."""
        hit = self._search_cache.get(key)
        if hit and now() - hit[0] < ttl:
            return hit[1]
        value = fn()
        if len(self._search_cache) > 200:
            self._search_cache.clear()
        self._search_cache[key] = (now(), value)
        return value

    def _load_game(self, appid):
        g = self.db.one("SELECT * FROM games WHERE appid=?", appid)
        if g and g["store"] == "epic":   # Epic details are stored when the game is first listed
            return (json.loads(g["details_json"]) if g["details_json"] else None), None
        if g and g["details_json"] and now() - (g["details_at"] or 0) < 86400:
            return json.loads(g["details_json"]), None
        try:
            d = self.e.steam.details(appid)
        except SourceError as ex:
            return (json.loads(g["details_json"]) if g and g["details_json"] else None), str(ex)
        with self.db.tx() as c:
            self.e.upsert_game(c, {"appid": appid, "name": d["name"] or "App %d" % appid})
            c.execute("UPDATE games SET details_json=?, details_at=? WHERE appid=?", (json.dumps(d), now(), appid))
        return d, None

    def game(self, q, b, appid):
        country = self._country(q.get("country"))["code"]
        details, error = self._load_game(appid)
        try:
            prices = self._live_prices(appid, country) if self._price_is_old(appid, country) else {}
            if appid in prices and self.db.one("SELECT 1 FROM games WHERE appid=?", appid):
                with self.db.tx() as c:
                    self.e.save_price(c, appid, country, prices[appid])
        except SourceError as ex:
            error = error or str(ex)
        found = self._fetch_games([appid], country)
        g = found[0] if found else None
        if not g:
            raise ApiError(502 if error else 404, error or "Game not found")
        if g["store"] == "steam" and g["review_count"] is None:
            try:
                r = self.e.steam.reviews(appid)
                if r:
                    self.db.run("UPDATE games SET review_percent=?, review_count=? WHERE appid=?",
                                r["review_percent"], r["review_count"], appid)
                    g.update(r)
            except SourceError:
                pass
        history = self.db.all("""SELECT currency,final,discount,recorded_at FROM price_history
          WHERE appid=? AND country=? ORDER BY id DESC LIMIT 200""", appid, country)
        return {"game": g, "details": details, "history": history[::-1], "error": error}

    def _live_prices(self, appid, country):
        row = self.db.one("SELECT store, external FROM games WHERE appid=?", appid)
        if row and row["store"] == "epic":
            return self.e.epic.offer_prices({appid: tuple(row["external"].split(":", 1))}, country) if row["external"] else {}
        return self.e.live_steam_prices([appid], country)

    def _price_is_old(self, appid, country):
        r = self.db.one("SELECT updated_at FROM prices WHERE appid=? AND country=?", appid, country)
        return not r or now() - r["updated_at"] > 900

    # ---------- watchlist
    def watchlist(self, q, b):
        rates = self.e.rates()
        rows = self.db.all("""SELECT w.*, g.name, g.image, g.store, g.slug, co.name AS country_name, co.local_currency,
          p.final, p.initial, p.discount, p.currency AS price_currency, p.updated_at AS price_at
          FROM watchlist w JOIN games g ON g.appid=w.appid JOIN countries co ON co.code=w.country
          LEFT JOIN prices p ON p.appid=w.appid AND p.country=w.country ORDER BY w.created_at DESC, w.id DESC""")
        for w in rows:
            w["current"] = w["difference"] = None
            cur = w["price_currency"]
            if w["final"] is not None:
                display = w["target_currency"] or cur
                w["current"] = convert(w["final"] / 100, cur, display, rates)
                if w["current"] is not None and w["target"] is not None:
                    w["difference"] = w["current"] - w["target"]
            w["dropped"] = (w["final"] is not None and w["added_price"] is not None
                            and w["currency"] == cur and w["final"] < w["added_price"])
            if w["final"] is None:
                w["state"] = "unavailable"
            elif w["difference"] is not None and w["difference"] <= 1e-9:
                w["state"] = "reached"
            elif w["dropped"]:
                w["state"] = "dropped"
            else:
                w["state"] = "waiting"
        return {"items": rows}

    def _validate_watch(self, b, country_row, currencies):
        """currencies: the store's currencies that make sense for this game; the country's local currency is also allowed."""
        currencies = [c for c in currencies if c]
        mode = b.get("mode")
        if mode not in ("target", "any_drop"):
            raise ApiError(400, "Choose an alert type")
        if mode == "any_drop":
            return mode, None, None
        try:
            target = float(b.get("target"))
        except (TypeError, ValueError):
            raise ApiError(400, "Enter a target price") from None
        if not 0 < target < 1e12:
            raise ApiError(400, "Target price must be greater than zero")
        cur = b.get("target_currency") or (currencies[0] if currencies else country_row["local_currency"])
        if cur not in currencies and cur != country_row["local_currency"]:
            raise ApiError(400, "Unsupported target currency")
        return mode, target, cur

    def watch_add(self, q, b):
        country = self._country(b.get("country"))
        try:
            appid = int(b.get("appid"))
        except (TypeError, ValueError):
            raise ApiError(400, "Invalid game") from None
        if self.db.one("SELECT 1 FROM watchlist WHERE appid=? AND country=?", appid, country["code"]):
            raise ApiError(409, "This game is already watched in %s. Edit it from My Watchlist, or pick another country." % country["name"])
        game = self.db.one("SELECT store FROM games WHERE appid=?", appid)
        if game is None and appid >= EPIC_BASE_ID:
            raise ApiError(404, "Game not found")
        prices = self._live_prices(appid, country["code"])
        if appid not in prices:
            raise ApiError(502, "The store returned no data for this game")
        p = prices[appid]
        currencies = [p["currency"]] if p else []
        if not game or game["store"] == "steam":
            currencies.append(self.e.steam_currency(country["code"]))
        mode, target, cur = self._validate_watch(b, country, currencies)
        if not game:
            _, err = self._load_game(appid)
            if err:
                raise ApiError(502, err)
        with self.db.tx() as c:
            self.e.save_price(c, appid, country["code"], p)
            wid = c.execute("""INSERT INTO watchlist(appid,country,mode,target,target_currency,added_price,
              last_seen_price,currency,created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                            (appid, country["code"], mode, target, cur, p and p["final"], p and p["final"],
                             p and p["currency"], now())).lastrowid
        if p:  # a target that is already met should alert right away
            self.e._evaluate(wid, prices, self.e.rates())
            threading.Thread(target=self.e.deliver, daemon=True).start()
        return {"id": wid}

    def watch_edit(self, q, b, wid):
        w = self.db.one("SELECT * FROM watchlist WHERE id=?", wid)
        if not w:
            raise ApiError(404, "Watch not found")
        country = self._country(w["country"])
        game = self.db.one("SELECT store FROM games WHERE appid=?", w["appid"])
        currencies = [w["currency"], w["target_currency"]]
        if game and game["store"] == "steam":
            currencies.append(self.e.steam_currency(w["country"]))
        mode, target, cur = self._validate_watch(b, country, currencies)
        self.db.run("UPDATE watchlist SET mode=?, target=?, target_currency=?, last_alert_price=NULL, error=NULL WHERE id=?",
                    mode, target, cur, wid)
        return {"ok": True}

    def watch_delete(self, q, b, wid):
        with self.db.tx() as c:
            c.execute("DELETE FROM notifications WHERE watch_id=? AND status='pending'", (wid,))
            c.execute("DELETE FROM watchlist WHERE id=?", (wid,))
        return {"ok": True}

    # ---------- settings / notifications
    def settings(self, q, b):
        cfg = self.e.telegram_config()
        return {"check_interval_minutes": self.e.interval_minutes(),  # the token itself is never returned
                "telegram_configured": bool(cfg), "telegram_chat_id": cfg[1] if cfg else "",
                "device": self.e.device}

    def settings_save(self, q, b):
        if "check_interval_minutes" in b:
            try:
                n = int(b["check_interval_minutes"])
            except (TypeError, ValueError):
                raise ApiError(400, "Interval must be a number") from None
            if not 15 <= n <= 1440:
                raise ApiError(400, "Interval must be between 15 minutes and 24 hours")
            self.db.set_setting("check_interval_minutes", n)
            self.on_interval_change()
        if b.get("telegram_token"):
            token = str(b["telegram_token"]).strip()
            if not re.fullmatch(r"\d+:[\w-]+", token):
                raise ApiError(400, "That does not look like a Telegram bot token")
            self.db.set_setting("telegram_token", token)
        if b.get("telegram_chat_id"):
            self.db.set_setting("telegram_chat_id", str(b["telegram_chat_id"]).strip())
        if b.get("telegram_clear"):
            self.db.run("DELETE FROM settings WHERE key IN ('telegram_token','telegram_chat_id')")
        return self.settings(q, b)

    def telegram_test(self, q, b):
        cfg = self.e.telegram_config()
        if not cfg:
            raise ApiError(400, "Save the bot token and chat ID first")
        self.e.telegram(cfg[0], cfg[1], "STEAM RADAR\n\nTelegram notifications are working.")
        return {"ok": True}

    def notifications(self, q, b):
        return {"items": self.db.all("""SELECT id,title,body,url,created_at FROM notifications
          WHERE channel='app' ORDER BY id DESC LIMIT 50""")}

    # ---------- connected accounts and library
    def accounts(self, q, b):
        lib = self.e.library
        return {"device": self.e.device, "accounts": [lib.public(s) for s in ("steam", "epic")],
                "pending": len(lib.pending_epic_claims())}

    def account_delete(self, q, b, store):
        self.e.library.disconnect(store)
        return self.accounts(q, b)

    def account_sync(self, q, b, store):
        if not self.db.one("SELECT 1 FROM accounts WHERE store=?", store):
            raise ApiError(400, "Sign in first")
        self.e.library.sync_async(store)
        return self.accounts(q, b)

    def account_save(self, q, b, store):
        if "auto_claim" in b:
            self.db.set_setting("auto_claim:" + store, "1" if b["auto_claim"] else "0")
        return self.accounts(q, b)

    def library(self, q, b):
        lib = self.e.library
        try:
            page = max(1, int(q.get("page") or 1))
        except ValueError:
            raise ApiError(400, "Bad page") from None
        store = q.get("store") if q.get("store") in ("steam", "epic") else None
        items, total = lib.items(store, (q.get("q") or "").strip(), page)
        out = {"items": items, "total": total, "page": page, "pages": max(1, -(-total // 48)), "counts": lib.counts()}
        if page == 1:
            out.update(claims=lib.recent_claims(), pending=lib.pending_epic_claims(),
                       accounts=[lib.public(s) for s in ("steam", "epic")], device=self.e.device)
        return out

    def game_claim(self, q, b, appid):
        """The Add to Library button: put a game that is free right now into the signed-in account."""
        country = self._country(b.get("country") or q.get("country"))["code"]
        try:
            out = self.e.library.claim_now(appid, country)
        except NotAllowed as ex:
            raise ApiError(400, str(ex)) from None
        return dict(out, device=self.e.device)

    def game_auto_add(self, q, b, appid):
        try:
            self.e.library.set_auto_add(appid, bool(b.get("enabled")))
        except NotAllowed as ex:
            raise ApiError(400, str(ex)) from None
        return {"auto_add": self.e.library.auto_add(appid)}
