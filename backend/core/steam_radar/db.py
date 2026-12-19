"""SQLite storage. All SQL lives in this package; the schema is plain relational
SQL so moving to PostgreSQL means swapping this module's connection layer."""
import sqlite3
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS countries (
  code TEXT PRIMARY KEY, name TEXT NOT NULL,
  local_currency TEXT NOT NULL, steam_currency TEXT);
CREATE TABLE IF NOT EXISTS games (
  appid INTEGER PRIMARY KEY, name TEXT NOT NULL, image TEXT,
  review_percent INTEGER, review_count INTEGER, release_date TEXT, release_ts INTEGER,
  players INTEGER, details_json TEXT, details_at INTEGER, updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS prices (
  appid INTEGER NOT NULL REFERENCES games(appid), country TEXT NOT NULL REFERENCES countries(code),
  currency TEXT, final INTEGER, initial INTEGER, discount INTEGER NOT NULL DEFAULT 0,
  discount_since INTEGER, updated_at INTEGER NOT NULL,
  PRIMARY KEY (appid, country));
CREATE TABLE IF NOT EXISTS price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, appid INTEGER NOT NULL, country TEXT NOT NULL,
  currency TEXT NOT NULL, final INTEGER NOT NULL, initial INTEGER, discount INTEGER NOT NULL,
  recorded_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_history ON price_history(appid, country, recorded_at);
CREATE TABLE IF NOT EXISTS list_items (
  list TEXT NOT NULL, country TEXT NOT NULL, appid INTEGER NOT NULL,
  position INTEGER NOT NULL, fetched_at INTEGER NOT NULL,
  PRIMARY KEY (list, country, appid));
CREATE TABLE IF NOT EXISTS watchlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT, appid INTEGER NOT NULL REFERENCES games(appid),
  country TEXT NOT NULL REFERENCES countries(code),
  mode TEXT NOT NULL CHECK (mode IN ('target','any_drop')),
  target REAL, target_currency TEXT,
  added_price INTEGER, last_seen_price INTEGER, last_alert_price INTEGER,
  currency TEXT, created_at INTEGER NOT NULL, checked_at INTEGER, error TEXT,
  UNIQUE (appid, country));
CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, watch_id INTEGER, appid INTEGER NOT NULL,
  country TEXT NOT NULL, channel TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
  url TEXT NOT NULL, price INTEGER, status TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0, error TEXT, created_at INTEGER NOT NULL, sent_at INTEGER);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS push_subscriptions (
  endpoint TEXT PRIMARY KEY, subscription TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS epic_ids (id INTEGER PRIMARY KEY AUTOINCREMENT, external TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS promotions (
  appid INTEGER NOT NULL, country TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('now','upcoming')),
  starts_at INTEGER, ends_at INTEGER, fetched_at INTEGER NOT NULL,
  PRIMARY KEY (appid, country, kind));
CREATE TABLE IF NOT EXISTS accounts (
  store TEXT PRIMARY KEY, display TEXT, cookies TEXT, tokens TEXT,
  status TEXT NOT NULL DEFAULT 'ok', error TEXT, connected_at INTEGER NOT NULL, synced_at INTEGER);
CREATE TABLE IF NOT EXISTS library (
  store TEXT NOT NULL, item_id TEXT NOT NULL, name TEXT, image TEXT, appid INTEGER,
  source TEXT NOT NULL DEFAULT 'synced', first_seen INTEGER NOT NULL, PRIMARY KEY (store, item_id));
CREATE TABLE IF NOT EXISTS auto_add (appid INTEGER PRIMARY KEY, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS claims (
  id INTEGER PRIMARY KEY AUTOINCREMENT, store TEXT NOT NULL, appid INTEGER NOT NULL, title TEXT NOT NULL,
  window_end INTEGER NOT NULL, status TEXT NOT NULL, message TEXT, url TEXT, attempts INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, UNIQUE (store, appid, window_end));
CREATE TABLE IF NOT EXISTS fx_rates (
  currency TEXT PRIMARY KEY, per_usd REAL NOT NULL, updated_at INTEGER NOT NULL);
"""

# code, name, local currency (what people think in; Steam's own currency is discovered)
COUNTRIES = [
    ("EG", "Egypt", "EGP"), ("SA", "Saudi Arabia", "SAR"), ("AE", "United Arab Emirates", "AED"),
    ("KW", "Kuwait", "KWD"), ("QA", "Qatar", "QAR"), ("BH", "Bahrain", "BHD"), ("OM", "Oman", "OMR"),
    ("JO", "Jordan", "JOD"), ("IQ", "Iraq", "IQD"), ("LB", "Lebanon", "LBP"), ("MA", "Morocco", "MAD"),
    ("DZ", "Algeria", "DZD"), ("TN", "Tunisia", "TND"), ("TR", "Turkey", "TRY"),
    ("US", "United States", "USD"), ("GB", "United Kingdom", "GBP"), ("DE", "Germany", "EUR"),
    ("FR", "France", "EUR"), ("PL", "Poland", "PLN"), ("UA", "Ukraine", "UAH"),
    ("BR", "Brazil", "BRL"), ("IN", "India", "INR"), ("JP", "Japan", "JPY"),
    ("KR", "South Korea", "KRW"), ("CA", "Canada", "CAD"), ("AU", "Australia", "AUD"),
    ("ZA", "South Africa", "ZAR"), ("KZ", "Kazakhstan", "KZT"),
]


EPIC_BASE_ID = 10_000_000_000   # Epic offers get ids above any Steam appid, so one id space serves both stores


def now():
    return int(time.time())


class DB:
    def __init__(self, path):
        self.path = str(path)
        with self.tx() as c:
            c.executescript(SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(games)")}
            for col, ddl in (("store", "TEXT NOT NULL DEFAULT 'steam'"), ("external", "TEXT"), ("slug", "TEXT"), ("developer", "TEXT")):
                if col not in cols:  # databases created before Epic support
                    c.execute("ALTER TABLE games ADD COLUMN %s %s" % (col, ddl))
            c.executemany(
                "INSERT OR IGNORE INTO countries(code,name,local_currency) VALUES (?,?,?)", COUNTRIES)

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        try:
            with c:
                yield c
        finally:
            c.close()

    def all(self, sql, *args):
        with self.tx() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def one(self, sql, *args):
        rows = self.all(sql, *args)
        return rows[0] if rows else None

    def run(self, sql, *args):
        with self.tx() as c:
            return c.execute(sql, args).lastrowid

    def setting(self, key, default=None):
        r = self.one("SELECT value FROM settings WHERE key=?", key)
        return r["value"] if r else default

    def set_setting(self, key, value):
        self.run("INSERT INTO settings(key,value) VALUES (?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, str(value))
