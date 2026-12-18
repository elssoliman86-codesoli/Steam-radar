import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
from steam_radar.api import Api
from steam_radar.db import DB
from steam_radar.engine import Engine, wilson
from steam_radar.steam import SourceError, money_to_cents, parse_search_html

APP = 1091500


class FakeSteam:
    """Test double only; the app itself always talks to Steam."""
    def __init__(self):
        self.price = {"currency": "USD", "final": 4499, "initial": 4499, "discount": 0}
        self.fail = False
        self.rates = {"USD": 1.0, "EGP": 50.0}

    def prices(self, appids, country):
        if self.fail:
            raise SourceError("rate limited")
        return {a: (dict(self.price) if self.price else None) for a in appids}

    def details(self, appid):
        return {"name": "Cyberpunk 2077"}

    def fx(self):
        return self.rates

    def concurrent(self):
        raise SourceError("unavailable")

    def search(self, country, start=0, count=100, **kw):
        if start:
            return []
        return [{"appid": APP, "name": "Cyberpunk 2077", "image": None, "release_date": None, "release_ts": None,
                 "review_percent": 86, "review_count": 800000, "final": 2249, "initial": 4499, "discount": 50}]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent = []
        self.steam = FakeSteam()
        self.tg_fail = False

        def tg(token, chat, text):
            if self.tg_fail:
                raise SourceError("telegram down")
            self.sent.append(text)

        self.e = Engine(DB(self.tmp.name + "/t.db"), self.steam, telegram=tg)
        self.api = Api(self.e)
        self.e.db.set_setting("telegram_token", "1:abc")
        self.e.db.set_setting("telegram_chat_id", "42")

    def tearDown(self):
        for t in list(self.e._refreshing.values()):   # background catalog refreshes must finish before the DB is removed
            t.join(5)
        self.tmp.cleanup()

    def add(self, country="EG", **kw):
        body = dict({"appid": APP, "country": country, "mode": "target", "target": 30, "target_currency": "USD"}, **kw)
        r = self.api.dispatch("POST", "/api/watchlist", {}, body)
        self.e.deliver()
        return r

    def at(self, cents):
        self.steam.price = {"currency": "USD", "final": cents, "initial": 4499, "discount": 0}
        self.e.check_all()
        import time; time.sleep(0.02)
        return len(self.sent)


class Alerts(Base):
    def test_target_and_dedupe(self):
        self.assertEqual(self.add()[0], 200)
        self.assertEqual(self.at(3500), 0)
        self.assertEqual(self.at(2999), 1)
        self.assertEqual(self.at(2999), 1)   # same drop: no repeat
        self.assertEqual(self.at(1999), 2)   # deeper drop: new alert
        self.assertEqual(self.at(2499), 2)   # up but still under target
        self.assertEqual(self.at(4499), 2)   # re-arms
        self.assertEqual(self.at(2999), 3)

    def test_exactly_at_target(self):
        self.add(target=29.99)
        self.assertEqual(self.at(2999), 1)

    def test_already_met_on_add(self):
        self.add(target=50)
        import time; time.sleep(0.1)
        self.assertEqual(len(self.sent), 1)

    def test_egp_target(self):
        self.add(target=500, target_currency="EGP")
        self.assertEqual(self.at(1100), 0)   # 550 EGP
        self.assertEqual(self.at(900), 1)    # 450 EGP
        self.assertIn("EGP", self.sent[0])

    def test_no_rate_no_alert(self):
        self.steam.rates = {}
        self.add(target=500, target_currency="EGP")
        self.assertEqual(self.at(1), 0)

    def test_any_drop(self):
        self.add(mode="any_drop", target=None)
        self.assertEqual(self.at(4499), 0)
        self.assertEqual(self.at(3999), 1)
        self.assertEqual(self.at(3999), 1)
        self.assertEqual(self.at(4499), 1)
        self.assertEqual(self.at(3999), 2)

    def test_currency_change_is_not_a_drop(self):
        self.add(mode="any_drop")
        self.steam.price = {"currency": "EUR", "final": 100, "initial": 100, "discount": 0}
        self.e.check_all()
        self.assertEqual(self.sent, [])

    def test_source_failure_keeps_state(self):
        self.add()
        self.steam.fail = True
        self.e.check_all()
        self.assertIn("rate limited", self.e.db.one("SELECT error FROM watchlist")["error"])

    def test_telegram_retry(self):
        self.add()
        self.tg_fail = True
        self.assertEqual(self.at(2000), 0)
        self.tg_fail = False
        self.e.deliver()
        self.assertEqual(len(self.sent), 1)
        self.e.deliver()
        self.assertEqual(len(self.sent), 1)

    def test_device_queue(self):
        self.e.device = True
        self.add()
        self.at(2000)
        self.assertEqual(len(self.e.take_device_notifications()), 1)
        self.assertEqual(self.e.take_device_notifications(), [])

    def test_history_only_on_change(self):
        self.add()
        for c in (4499, 4499, 3000, 3000, 4499):
            self.at(c)
        self.assertEqual(len(self.e.db.all("SELECT * FROM price_history")), 3)


class ApiTests(Base):
    def test_same_game_different_countries(self):
        self.assertEqual(self.add()[0], 200)
        self.assertEqual(self.add(country="US")[0], 200)
        self.assertEqual(self.add()[0], 409)

    def test_validation(self):
        self.assertEqual(self.add(target=-1)[0], 400)
        self.assertEqual(self.add(target="abc")[0], 400)
        self.assertEqual(self.add(country="XX")[0], 400)

    def test_edit_delete(self):
        wid = self.add()[1]["id"]
        self.assertEqual(self.api.dispatch("PATCH", "/api/watchlist/%d" % wid, {}, {"mode": "target", "target": 10, "target_currency": "USD"})[0], 200)
        self.assertEqual(self.api.dispatch("GET", "/api/watchlist", {}, None)[1]["items"][0]["target"], 10)
        self.api.dispatch("DELETE", "/api/watchlist/%d" % wid, {}, None)
        self.assertEqual(self.api.dispatch("GET", "/api/watchlist", {}, None)[1]["items"], [])

    def test_states(self):
        self.add()
        get = lambda: self.api.dispatch("GET", "/api/watchlist", {}, None)[1]["items"][0]["state"]
        self.assertEqual(get(), "waiting")
        self.at(4000); self.assertEqual(get(), "dropped")
        self.at(2500); self.assertEqual(get(), "reached")

    def test_token_never_returned(self):
        r = self.api.dispatch("GET", "/api/settings", {}, None)[1]
        self.assertNotIn("1:abc", str(r))

    def test_interval_bounds(self):
        self.assertEqual(self.api.dispatch("PUT", "/api/settings", {}, {"check_interval_minutes": 5})[0], 400)
        self.assertEqual(self.api.dispatch("PUT", "/api/settings", {}, {"check_interval_minutes": 30})[0], 200)
        self.assertEqual(self.e.interval_minutes(), 30)

    def test_catalog_survives_missing_player_counts(self):
        self.e.refresh_catalog("EG")
        r = self.api.dispatch("GET", "/api/games", {"section": "deals", "country": "EG"}, None)[1]
        self.assertEqual(r["total"], 1)
        self.assertIsNone(r["items"][0]["players"])
        self.assertIn("player counts", self.e.db.setting("catalog_error:EG"))


class Parsing(unittest.TestCase):
    def test_money(self):
        for text, cents in [("$29.99", 2999), ("$1,299.99", 129999), ("1.299,99€", 129999), ("¥ 7,480", 748000), ("", None)]:
            self.assertEqual(money_to_cents(text), cents, text)

    def test_search_row(self):
        h = '''<a href="https://store.steampowered.com/app/3240220/x/" data-ds-appid="3240220" class="search_result_row ds_collapse_flag">
          <img src="https://cdn/capsule.jpg"><span class="title">Grand Theft Auto V Enhanced</span>
          <div class="search_released responsive_secondrow">4 Mar, 2025</div>
          <span class="search_review_summary positive" data-tooltip-html="Very Positive&lt;br&gt;82% of the 88,072 user reviews for this game are positive."></span>
          <div class="x" data-price-final="1499"><div class="discount_pct">-50%</div>
          <div class="discount_original_price">$29.99</div></div></a>'''
        g, = parse_search_html(h)
        self.assertEqual((g["appid"], g["review_percent"], g["review_count"], g["final"], g["initial"], g["discount"]),
                         (3240220, 82, 88072, 1499, 2999, 50))
        self.assertIsNotNone(g["release_ts"])

    def test_wilson_penalises_few_reviews(self):
        self.assertGreater(wilson(95, 50000), wilson(100, 5))


if __name__ == "__main__":
    unittest.main()
