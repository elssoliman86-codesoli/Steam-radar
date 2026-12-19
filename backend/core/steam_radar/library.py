"""Connected store accounts: one library for Steam and Epic, plus claiming games that are free right now.

Safety rules that are enforced here, not left to the UI:
- Nothing is ever claimed unless the store reports a price of exactly 0 at the moment of the claim
  (a paid game that is 100% off). Steam Radar never buys anything.
- Each (store, game, free window) is handled once, so a failed or declined claim is not repeated every few minutes.
- The sign-in itself is created by the user on the store's own login page; only the resulting session is kept, on this device."""
import json
import logging
import threading

from .accounts import EpicAccount, SignedOut, SteamAccount
from .db import now
from .steam import SourceError

log = logging.getLogger("steam_radar")

STORES = ("steam", "epic")
SYNC_EVERY = 6 * 3600
RETRY_EVERY = 6 * 3600
MAX_ATTEMPTS = 3
MAX_CLAIMS_PER_TICK = 10
MAX_NAME_LOOKUPS = 150
SKIPPED_STEAM_TYPES = {1, 4, 11, 12}   # demo, DLC, music, beta: not games you would browse in a library
STEAM_IMG = "https://cdn.cloudflare.steamstatic.com/steam/apps/%d/header.jpg"


class NotAllowed(SourceError):
    """The request can't be done in the current state (not signed in, not free). Shown to the user as is."""


class Library:
    def __init__(self, engine, steam_factory=None, epic_factory=None):
        self.e, self.db = engine, engine.db
        http = lambda: getattr(self.e.steam, "http", None)
        self.steam_factory = steam_factory or (lambda cookies: SteamAccount(http(), cookies))
        self.epic_factory = epic_factory or (lambda cookies, tokens: EpicAccount(http(), cookies, tokens))
        self._sync_locks = {s: threading.Lock() for s in STORES}
        self.threads = {}

    # ---------- accounts
    def _row(self, store):
        return self.db.one("SELECT * FROM accounts WHERE store=?", store)

    def _client(self, row):
        if row["store"] == "steam":
            return self.steam_factory(row["cookies"])
        return self.epic_factory(row["cookies"], json.loads(row["tokens"] or "{}"))

    def _save_tokens(self, store, client):
        if store == "epic":
            self.db.run("UPDATE accounts SET tokens=? WHERE store=?", json.dumps(client.tokens), store)

    def auto_claim(self, store):
        return self.db.setting("auto_claim:" + store, "1") != "0"

    def public(self, store):
        """What the UI may see: never the cookies or tokens."""
        r = self._row(store)
        out = {"store": store, "connected": bool(r), "auto_claim": self.auto_claim(store)}
        if r:
            out.update(display=r["display"], status=r["status"], error=r["error"],
                       connected_at=r["connected_at"], synced_at=r["synced_at"],
                       count=self.db.one("SELECT COUNT(*) n FROM library WHERE store=? AND source!='skip'", store)["n"])
        return out

    def connect(self, store, cookies, code=None):
        if store not in STORES:
            raise SourceError("Unknown store")
        cookies = (cookies or "").strip()
        if not cookies and not (store == "epic" and code):
            raise SignedOut("No sign-in found")
        client = self._client({"store": store, "cookies": cookies, "tokens": None})
        if store == "epic" and code:
            client.authorize(code)
        info = client.verify()          # raises SignedOut / SourceError when the session is not valid
        t = now()
        with self.db.tx() as c:
            c.execute("""INSERT INTO accounts(store,display,cookies,tokens,status,error,connected_at)
              VALUES (?,?,?,?, 'ok', NULL, ?) ON CONFLICT(store) DO UPDATE SET display=excluded.display,
              cookies=excluded.cookies, tokens=excluded.tokens, status='ok', error=NULL""",
                      (store, info["display"], cookies, json.dumps(getattr(client, "tokens", None) or {}), t))
        self.sync_async(store)
        return self.public(store)

    def sync_async(self, store):
        """Reading a big library takes a while; do it in the background and let the UI poll."""
        t = self.threads.get(store)
        if t and t.is_alive():
            return

        def work():
            try:
                self.sync(store)
            except Exception as ex:
                log.warning("sync %s: %s", store, ex)

        self.threads[store] = t = threading.Thread(target=work, daemon=True)
        t.start()

    def refresh_session(self, store, cookies):
        """The app hands over the browser session again now and then so it never goes stale. An expired
        account is given one chance to recover with the new session."""
        row = self._row(store)
        cookies = (cookies or "").strip()
        if not row or not cookies:
            return
        if row["status"] == "ok":
            if cookies != row["cookies"]:
                self.db.run("UPDATE accounts SET cookies=? WHERE store=?", cookies, store)
            return
        try:
            self.connect(store, cookies)
        except SourceError:
            pass

    def disconnect(self, store):
        with self.db.tx() as c:
            c.execute("DELETE FROM accounts WHERE store=?", (store,))
            c.execute("DELETE FROM library WHERE store=?", (store,))
            c.execute("DELETE FROM claims WHERE store=? AND status IN ('pending','needs_user')", (store,))

    def _expired(self, store, ex):
        row = self._row(store)
        if not row:
            return
        self.db.run("UPDATE accounts SET status='expired', error=? WHERE store=?", str(ex), store)
        if row["status"] != "expired":    # tell the user once, not on every check
            name = "Steam" if store == "steam" else "Epic Games"
            self.e.queue_notification("STEAM RADAR", "Your %s sign-in has expired.\nOpen Settings and sign in again so your "
                                      "library stays up to date and free games can be claimed." % name,
                                      "", 0)

    # ---------- library sync
    def sync(self, store):
        row = self._row(store)
        if not row:
            raise SourceError("Not signed in")
        client = self._client(row)
        with self._sync_locks[store]:
            try:
                (self._sync_steam if store == "steam" else self._sync_epic)(client)
            except SignedOut as ex:
                self._save_tokens(store, client)
                self._expired(store, ex)
                raise
        self._save_tokens(store, client)
        self.db.run("UPDATE accounts SET synced_at=?, status='ok', error=NULL WHERE store=?", now(), store)

    def _sync_steam(self, client):
        owned = client.owned()
        keep = {str(a) for a in owned}
        t = now()
        with self.db.tx() as c:
            for a in owned:
                c.execute("INSERT OR IGNORE INTO library(store,item_id,appid,first_seen,source) VALUES ('steam',?,?,?, 'synced')",
                          (str(a), a, t))
            # a game that left the account (refund, removal) leaves the library too
            gone = [r["item_id"] for r in c.execute("SELECT item_id FROM library WHERE store='steam'") if r["item_id"] not in keep]
            c.executemany("DELETE FROM library WHERE store='steam' AND item_id=?", [(g,) for g in gone])
        for _ in range(30):     # 100 apps per request; a first sync of a large library fills in over a few seconds
            todo = [r["appid"] for r in self.db.all(
                "SELECT appid FROM library WHERE store='steam' AND name IS NULL AND source!='skip' LIMIT 100")]
            if not todo:
                break
            try:
                names = self.e.steam.names(todo, self.e.home_country())
            except SourceError as ex:
                log.warning("steam names: %s", ex)
                break
            with self.db.tx() as c:
                for a in todo:
                    if a in names:
                        name, typ = names[a]
                        if typ in SKIPPED_STEAM_TYPES:
                            c.execute("UPDATE library SET source='skip' WHERE store='steam' AND item_id=?", (str(a),))
                        else:
                            c.execute("UPDATE library SET name=?, image=? WHERE store='steam' AND item_id=?",
                                      (name, STEAM_IMG % a, str(a)))
                    else:   # apps that left the store are not returned; show them by number instead of retrying forever
                        c.execute("UPDATE library SET name=?, image=? WHERE store='steam' AND item_id=?",
                                  ("Steam app %d" % a, STEAM_IMG % a, str(a)))
        self.db.run("""UPDATE library SET source='claimed' WHERE store='steam' AND source='synced'
          AND appid IN (SELECT appid FROM claims WHERE store='steam' AND status='claimed')""")

    def _sync_epic(self, client):
        items = client.library()
        t = now()
        with self.db.tx() as c:
            for ns, cid in items:
                c.execute("INSERT OR IGNORE INTO library(store,item_id,first_seen,source) VALUES ('epic',?,?, 'synced')",
                          ("%s:%s" % (ns, cid), t))
        todo = [r["item_id"] for r in self.db.all("""SELECT item_id FROM library WHERE store='epic' AND name IS NULL
          AND source='synced' LIMIT ?""", MAX_NAME_LOOKUPS)]
        for item_id in todo:
            ns, cid = item_id.split(":", 1)
            try:
                title, image, is_game = client.title(ns, cid)
            except SignedOut:
                raise
            except SourceError as ex:
                log.warning("epic title %s: %s", item_id, ex)
                continue
            if not title or not is_game:
                self.db.run("UPDATE library SET source='skip' WHERE store='epic' AND item_id=?", item_id)
                continue
            game = self.db.one("SELECT appid FROM games WHERE store='epic' AND external LIKE ? LIMIT 1", ns + ":%")
            self.db.run("UPDATE library SET name=?, image=?, appid=? WHERE store='epic' AND item_id=?",
                        title, image, game["appid"] if game else None, item_id)
        # a game we put in the library ourselves is replaced by the account's real record once it appears there
        self.db.run("""DELETE FROM library WHERE store='epic' AND source='claimed' AND EXISTS (
          SELECT 1 FROM library s WHERE s.store='epic' AND s.source='synced' AND s.name IS NOT NULL
          AND substr(s.item_id,1,instr(s.item_id,':')) = substr(library.item_id,1,instr(library.item_id,':')))""")

    def owned_epic_namespaces(self):
        return {r["item_id"].split(":", 1)[0] for r in self.db.all("SELECT item_id FROM library WHERE store='epic'")}

    # ---------- free games
    def _claim_row(self, store, appid, window_end):
        return self.db.one("SELECT * FROM claims WHERE store=? AND appid=? AND window_end=?", store, appid, window_end)

    def _set_claim(self, cid, status, message=None):
        self.db.run("UPDATE claims SET status=?, message=?, updated_at=? WHERE id=?", status, message, now(), cid)

    def process_free_games(self):
        country = self.e.home_country()
        out = {"steam": 0, "epic": 0}
        for r in self.db.all("""SELECT id FROM claims WHERE store='epic' AND status IN ('needs_user','pending') AND window_end < ?""", now()):
            self._set_claim(r["id"], "expired", "The offer ended")
        steam, epic = self._row("steam"), self._row("epic")
        if steam and steam["status"] == "ok" and self.auto_claim("steam"):
            out["steam"] = self._claim_steam(steam, country)
        if epic and epic["status"] == "ok" and self.auto_claim("epic"):
            out["epic"] = self._queue_epic(country)
        flagged = self._process_auto_add(country, steam, epic)
        out["steam"] += flagged["steam"]
        out["epic"] += flagged["epic"]
        return out

    # ---------- games the user asked to be added the moment they turn free
    def auto_add(self, appid):
        return bool(self.db.one("SELECT 1 FROM auto_add WHERE appid=?", appid))

    def set_auto_add(self, appid, enabled):
        g = self.db.one("SELECT store FROM games WHERE appid=?", appid)
        if not g:
            raise NotAllowed("Unknown game")
        if enabled:
            row = self._row(g["store"])
            if not row:
                raise NotAllowed("Sign in to %s in Settings first" % ("Steam" if g["store"] == "steam" else "Epic Games"))
            self.db.run("INSERT OR IGNORE INTO auto_add(appid, created_at) VALUES (?,?)", appid, now())
        else:
            self.db.run("DELETE FROM auto_add WHERE appid=?", appid)
        return enabled

    def _process_auto_add(self, country, steam, epic):
        out = {"steam": 0, "epic": 0}
        flagged = self.db.all("""SELECT g.appid, g.name, g.store FROM auto_add a JOIN games g ON g.appid=a.appid""")
        steam_games = [g for g in flagged if g["store"] == "steam"]
        if steam and steam["status"] == "ok" and steam_games:
            try:
                live = self.e.live_steam_prices([g["appid"] for g in steam_games], country)
            except SourceError as ex:
                log.warning("auto-add prices: %s", ex)
                live = {}
            free = [g for g in steam_games if live.get(g["appid"]) and live[g["appid"]]["final"] == 0 and live[g["appid"]]["initial"]]
            out["steam"] = self._claim_steam_games(steam, country, free)
        epic_ids = {g["appid"] for g in flagged if g["store"] == "epic"}
        if epic and epic["status"] == "ok" and epic_ids:
            out["epic"] = self._queue_epic(country, only=epic_ids)
        return out

    # ---------- the "Add to Library" button
    def claim_now(self, appid, country=None):
        """Add one free game to the signed-in account right now. Steam is done here; Epic needs the app's own page,
        so it returns a claim for the app to run."""
        g = self.db.one("SELECT * FROM games WHERE appid=?", appid)
        if not g:
            raise NotAllowed("Unknown game")
        store, country = g["store"], country or self.e.home_country()
        label = "Steam" if store == "steam" else "Epic Games"
        row = self._row(store)
        if not row:
            raise NotAllowed("Sign in to %s in Settings first" % label)
        if row["status"] != "ok":
            raise NotAllowed("Your %s sign-in expired. Sign in again in Settings." % label)
        if store == "steam":
            client = self._client(row)
            try:
                prev = self._claim_row("steam", appid, 0) or None
                status, message = self._steam_attempt(client, appid, g["name"], country, set(client.owned()), prev, notify=False)
            except SignedOut as ex:
                self._expired("steam", ex)
                raise NotAllowed("Your Steam sign-in expired. Sign in again in Settings.") from None
            if status == "notfree":
                raise NotAllowed("This game isn't free right now")
            if status == "failed":
                raise SourceError(message or "Steam did not add the game")
            return {"status": status}
        if not self.e.device:
            raise NotAllowed("Claiming on Epic works in the Steam Radar Android app")
        if g["external"] and g["external"].split(":", 1)[0] in self.owned_epic_namespaces():
            return {"status": "owned"}
        promo = self.db.one("""SELECT ends_at FROM promotions WHERE appid=? AND country=? AND kind='now' AND ends_at > ?""",
                            appid, country, now())
        if not promo:
            raise NotAllowed("This game isn't free right now")
        from .engine import store_url
        prev = self._claim_row("epic", appid, promo["ends_at"])
        if prev and prev["status"] in ("claimed", "owned"):
            return {"status": prev["status"]}
        url = store_url("epic", appid, g["slug"], g["name"], country)
        cid = self._upsert_claim("epic", appid, g["name"], promo["ends_at"], "needs_user", None, url, prev)
        return {"status": "needs_app", "claim_id": cid}

    def _claim_steam(self, row, country):
        candidates = self.db.all("""SELECT g.appid, g.name FROM list_items li JOIN games g ON g.appid=li.appid
          JOIN prices p ON p.appid=li.appid AND p.country=li.country
          WHERE li.list='steam_free' AND li.country=? AND p.final=0 AND p.initial>0 AND p.discount=100
          ORDER BY li.position LIMIT 40""", country)
        return self._claim_steam_games(row, country, candidates)

    def _due(self, store, appid, window_end):
        prev = self._claim_row(store, appid, window_end)
        if prev and (prev["status"] in ("claimed", "owned") or prev["attempts"] >= MAX_ATTEMPTS
                     or now() - prev["updated_at"] < RETRY_EVERY):
            return None
        return prev or False

    def _claim_steam_games(self, row, country, games):
        todo = []
        for g in games:
            prev = self._due("steam", g["appid"], 0)
            if prev is not None:
                todo.append((g, prev or None))
        if not todo:
            return 0
        client = self._client(row)
        try:
            owned = set(client.owned())
            return sum(1 for g, prev in todo[:MAX_CLAIMS_PER_TICK]
                       if self._steam_attempt(client, g["appid"], g["name"], country, owned, prev)[0] == "claimed")
        except SignedOut as ex:
            self._expired("steam", ex)
            return 0

    def _steam_attempt(self, client, appid, name, country, owned, prev, notify=True):
        """One claim, with every guard. Returns (status, message): claimed / owned / notfree / failed."""
        from .engine import store_url
        url = store_url("steam", appid, None, name, country)
        if appid in owned:
            self._upsert_claim("steam", appid, name, 0, "owned", "Already in your library", url, prev)
            return "owned", ""
        live = self.e.live_steam_prices([appid], country).get(appid)   # the price right now, not the cached one
        if not live or live["final"] != 0 or not live["initial"]:
            return "notfree", ""    # not free (any more): nothing to do, and certainly nothing to buy
        cid = self._upsert_claim("steam", appid, name, 0, "pending", None, url, prev)
        ok, message = False, ""
        pkg = self.e.steam.free_package(appid, country)
        if pkg is None:
            message = "Steam shows no free package for this game"
        else:
            ok, message = client.claim(pkg)
            if ok:
                ok = appid in set(client.owned())
                message = "" if ok else (message or "Steam did not add the game to the account")
        self._finish(cid, "steam", appid, name, "claimed" if ok else "failed", message, url, country, notify)
        return ("claimed", "") if ok else ("failed", message)

    def _upsert_claim(self, store, appid, title, window_end, status, message, url, prev):
        t = now()
        if prev:
            self.db.run("""UPDATE claims SET status=?, message=?, updated_at=?, attempts=attempts+? WHERE id=?""",
                        status, message, t, 1 if status == "pending" else 0, prev["id"])
            return prev["id"]
        return self.db.run("""INSERT INTO claims(store,appid,title,window_end,status,message,url,attempts,created_at,updated_at)
          VALUES (?,?,?,?,?,?,?,?,?,?)""", store, appid, title, window_end, status, message, url,
                           1 if status == "pending" else 0, t, t)

    def _finish(self, cid, store, appid, title, status, message, url, country, notify=True):
        self._set_claim(cid, status, message)
        if status == "claimed":
            t = now()
            with self.db.tx() as c:
                c.execute("""INSERT INTO library(store,item_id,name,image,appid,source,first_seen)
                  VALUES (?,?,?,?,?, 'claimed', ?) ON CONFLICT(store,item_id) DO UPDATE SET source='claimed'""",
                          (store, str(appid) if store == "steam" else self._epic_item(appid), title,
                           STEAM_IMG % appid if store == "steam" else self._image(appid), appid, t))
            if notify:
                self.e.queue_notification("STEAM RADAR", "Claimed for free on %s:\n%s\n\nIt is now in your Library." %
                                          ("Steam" if store == "steam" else "Epic Games", title), url, appid, country)
        elif notify and status == "failed" and self.db.one("SELECT attempts FROM claims WHERE id=?", cid)["attempts"] <= 1:
            self.e.queue_notification("STEAM RADAR", "%s is free on %s but could not be claimed automatically.\n%s\n\nTap to open the store." %
                                      (title, "Steam" if store == "steam" else "Epic Games", message or ""), url, appid, country)

    def _epic_item(self, appid):
        g = self.db.one("SELECT external FROM games WHERE appid=?", appid)
        return (g and g["external"]) or "claim:%d" % appid

    def _image(self, appid):
        g = self.db.one("SELECT image FROM games WHERE appid=?", appid)
        return g["image"] if g else None

    def _queue_epic(self, country, only=None):
        """Epic's checkout needs a real browser session, so the app claims through its own visible page.
        Here we only record what is free now and tell the user once."""
        from .engine import store_url
        owned_ns = self.owned_epic_namespaces()
        # Epic's own free window (a 100% promotion) decides this; its feed sometimes reports 0 as the normal price.
        # The page the app walks through still has to offer "Get" and an order total of 0 before anything is pressed.
        rows = self.db.all("""SELECT g.appid, g.name, g.slug, g.external, fr.ends_at FROM promotions fr
          JOIN games g ON g.appid=fr.appid WHERE fr.country=? AND fr.kind='now' AND fr.ends_at > ? AND g.store='epic'""",
                           country, now())
        new = 0
        for g in rows:
            if only is not None and g["appid"] not in only:
                continue
            if g["external"] and g["external"].split(":", 1)[0] in owned_ns:
                continue
            if self._claim_row("epic", g["appid"], g["ends_at"]):
                continue
            url = store_url("epic", g["appid"], g["slug"], g["name"], country)
            self._upsert_claim("epic", g["appid"], g["name"], g["ends_at"], "needs_user", None, url, None)
            self.e.queue_notification("STEAM RADAR", "Free on Epic Games right now:\n%s\n\nOpen Library in Steam Radar and tap "
                                      "Claim to add it to your account." % g["name"], url, g["appid"], country)
            new += 1
        return new

    def pending_epic_claims(self):
        return self.db.all("""SELECT id, appid, title, url, window_end FROM claims WHERE store='epic'
          AND status IN ('needs_user','pending') AND window_end > ? ORDER BY window_end""", now())

    def claim_result(self, claim_id, status, message=""):
        """Reported by the app after it tried to claim on Epic's page."""
        if status not in ("claimed", "owned", "failed", "needs_user"):
            raise SourceError("Unknown claim status")
        c = self.db.one("SELECT * FROM claims WHERE id=?", claim_id)
        if not c:
            raise SourceError("Unknown claim")
        if c["status"] in ("claimed", "owned"):
            return
        country = self.e.home_country()
        if status in ("claimed", "owned"):
            self._set_claim(claim_id, status, message)
            with self.db.tx() as cur:
                cur.execute("""INSERT INTO library(store,item_id,name,image,appid,source,first_seen)
                  VALUES ('epic',?,?,?,?, ?, ?) ON CONFLICT(store,item_id) DO NOTHING""",
                            (self._epic_item(c["appid"]), c["title"], self._image(c["appid"]), c["appid"],
                             "claimed" if status == "claimed" else "synced", now()))
            if status == "claimed":
                self.e.queue_notification("STEAM RADAR", "Claimed for free on Epic Games:\n%s\n\nIt is now in your Library." %
                                          c["title"], c["url"] or "", c["appid"], country)
        elif status == "failed":
            self._set_claim(claim_id, "needs_user", message)    # stays claimable until the offer ends
        else:
            self._set_claim(claim_id, status, message)

    # ---------- driver
    def tick(self):
        accounts = self.db.all("SELECT store, synced_at, status FROM accounts")
        if not accounts:
            return
        country = self.e.home_country()
        for a in accounts:
            self.e.ensure_catalog(country, store=a["store"])
            if a["status"] == "ok" and now() - (a["synced_at"] or 0) >= SYNC_EVERY:
                try:
                    self.sync(a["store"])
                except SourceError as ex:
                    log.warning("sync %s: %s", a["store"], ex)
        self.process_free_games()

    # ---------- reads for the UI
    def items(self, store=None, q="", page=1, per=48):
        where, args = ["l.source!='skip'", "l.name IS NOT NULL"], []
        if store in STORES:
            where.append("l.store=?")
            args.append(store)
        if q:
            where.append("l.name LIKE ?")
            args.append("%" + q.replace("%", "") + "%")
        w = " AND ".join(where)
        total = self.db.one("SELECT COUNT(*) n FROM library l WHERE " + w, *args)["n"]
        # a library entry without its own picture borrows the store listing's picture for the same game
        rows = self.db.all("""SELECT l.store, l.item_id, l.name, COALESCE(NULLIF(l.image,''), g.image) AS image, l.appid, l.source, l.first_seen
          FROM library l LEFT JOIN games g ON g.appid=l.appid WHERE %s ORDER BY l.name COLLATE NOCASE LIMIT ? OFFSET ?""" % w,
                           *args, per, (page - 1) * per)
        return rows, total

    def counts(self):
        return {r["store"]: r["n"] for r in self.db.all(
            "SELECT store, COUNT(*) n FROM library WHERE source!='skip' AND name IS NOT NULL GROUP BY store")}

    def recent_claims(self):
        return self.db.all("""SELECT id,store,appid,title,status,message,url,window_end,updated_at FROM claims
          WHERE status IN ('claimed','failed','needs_user') AND NOT (status='needs_user' AND window_end < ?)
          ORDER BY updated_at DESC LIMIT 20""", now())
