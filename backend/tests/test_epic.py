import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))
from steam_radar.epic import normalize, iso_ts
from steam_radar.engine import Engine, store_url
from steam_radar.steam import SourceError
from test_core import Base, FakeSteam
from steam_radar.api import Api

FUTURE = "2099-01-01T15:00:00.000Z"
NOW_START = "2020-01-01T15:00:00.000Z"


def element(title, oid, ns="ns1", original=3999, final=3999, cur="USD", dec=2, promo=None, upcoming=None, slug="game-%s", eff="2021-05-04T00:00:00.000Z"):
    def window(start, end, pct):
        return [{"promotionalOffers": [{"startDate": start, "endDate": end, "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": pct}}]}]
    return {"title": title, "id": oid, "namespace": ns, "description": "About " + title, "effectiveDate": eff,
            "keyImages": [{"type": "Thumbnail", "url": "http://t"}, {"type": "OfferImageWide", "url": "http://wide"}],
            "seller": {"name": "Studio"}, "productSlug": None, "urlSlug": "hash",
            "catalogNs": {"mappings": [{"pageSlug": slug % oid, "pageType": "productHome"}]}, "offerMappings": [],
            "price": {"totalPrice": {"discountPrice": final, "originalPrice": original, "currencyCode": cur, "currencyInfo": {"decimals": dec}}},
            "promotions": {"promotionalOffers": window(*promo) if promo else [], "upcomingPromotionalOffers": window(*upcoming) if upcoming else []}}


class FakeEpic:
    def __init__(self):
        self.free_rows = [normalize(element("Free Now", "a", final=0, promo=(NOW_START, FUTURE, 0))),
                          normalize(element("Free Soon", "b", upcoming=(FUTURE, "2099-01-08T15:00:00.000Z", 0)))]
        self.catalog = [normalize(element("Epic Hit", "c", original=5999, final=2999)),
                        normalize(element("Epic New", "d", original=1999, final=1999, eff="2024-02-02T00:00:00.000Z")),
                        normalize(element("Epic Future", "e", eff="2099-01-01T00:00:00.000Z"))]
        self.prices = {}
        self.fail = False

    def free(self, country):
        if self.fail: raise SourceError("epic down")
        return self.free_rows

    def browse(self, country, pages=1, **v):
        if self.fail: raise SourceError("epic down")
        return list(self.catalog)

    def search(self, country, term):
        return [r for r in self.catalog if term.lower() in r["name"].lower()]

    def offer_prices(self, offers, country):
        if self.fail: raise SourceError("epic down")
        return {k: self.prices[v[1]] for k, v in offers.items() if v[1] in self.prices}


class Parsing(unittest.TestCase):
    def test_normalize(self):
        r = normalize(element("Cyberpunk", "x", original=5999, final=2999))
        self.assertEqual((r["external"], r["slug"], r["image"], r["developer"]), ("ns1:x", "game-x", "http://wide", "Studio"))
        self.assertEqual(r["price"], {"currency": "USD", "final": 2999, "initial": 5999, "discount": 50})
        self.assertEqual(r["free"], [])
        self.assertEqual(r["release_date"], "4 May, 2021")

    def test_zero_decimal_currency_is_scaled(self):
        self.assertEqual(normalize(element("Y", "y", original=748, final=748, cur="JPY", dec=0))["price"]["final"], 74800)

    def test_free_windows(self):
        now = normalize(element("F", "f", final=0, promo=(NOW_START, FUTURE, 0)))
        self.assertEqual([w[0] for w in now["free"]], ["now"])
        soon = normalize(element("S", "s", upcoming=(FUTURE, FUTURE, 0)))
        self.assertEqual([w[0] for w in soon["free"]], ["upcoming"])
        sale = normalize(element("D", "d", promo=(NOW_START, FUTURE, 50)))
        self.assertEqual(sale["free"], [])     # a 50% sale is not a free game

    def test_incomplete_elements_are_skipped(self):
        self.assertIsNone(normalize({"title": "No ids"}))
        r = normalize({"id": "1", "namespace": "n", "title": "T", "price": {"totalPrice": None}})
        self.assertIsNone(r["price"])

    def test_store_urls(self):
        self.assertEqual(store_url("epic", 1, "my-game", "x", "EG"), "https://store.epicgames.com/en-US/p/my-game")
        self.assertIn("browse?q=A%20B", store_url("epic", 1, None, "A B", "EG"))
        self.assertIn("steampowered.com/app/5/?cc=eg", store_url("steam", 5, None, "x", "EG"))


class EpicEngine(Base):
    def setUp(self):
        super().setUp()
        self.epic = FakeEpic()
        self.e.epic = self.epic
        self.get = lambda section, **q: self.api.dispatch("GET", "/api/games", dict({"section": section, "country": "EG", "store": "epic"}, **q), None)[1]

    def refresh(self):
        self.e.refresh_epic("EG")

    def test_free_games_now_then_upcoming(self):
        self.refresh()
        items = self.get("epic_free")["items"]
        self.assertEqual([(g["name"], g["free_kind"]) for g in items], [("Free Now", "now"), ("Free Soon", "upcoming")])
        self.assertEqual(items[0]["store"], "epic")
        self.assertIsNotNone(items[0]["free_end"])

    def test_expired_free_promotion_disappears(self):
        self.refresh()
        self.e.db.run("UPDATE promotions SET ends_at=?", int(time.time()) - 5)
        self.assertEqual(self.get("epic_free")["items"], [])

    def test_sections(self):
        self.refresh()
        self.assertEqual([g["name"] for g in self.get("epic_deals")["items"]], ["Epic Hit"])
        self.assertEqual([g["name"] for g in self.get("epic_new")["items"]], ["Epic New", "Epic Hit"])   # future release hidden
        self.assertEqual(len(self.get("epic_popular")["items"]), 3)

    def test_steam_top50_excludes_epic(self):
        self.refresh(); self.e.refresh_catalog("EG")
        names = [g["name"] for g in self.api.dispatch("GET", "/api/games", {"section": "top50", "country": "EG"}, None)[1]["items"]]
        self.assertFalse([n for n in names if n.startswith("Epic") or n.startswith("Free")])

    def test_search(self):
        r = self.get("epic_popular", q="hit")
        self.assertEqual([g["name"] for g in r["items"]], ["Epic Hit"])

    def test_ids_are_stable_and_above_steam(self):
        self.refresh(); first = {g["name"]: g["appid"] for g in self.get("epic_popular")["items"]}
        self.refresh(); second = {g["name"]: g["appid"] for g in self.get("epic_popular")["items"]}
        self.assertEqual(first, second)
        self.assertTrue(all(a >= 10_000_000_000 for a in first.values()))

    def test_watch_epic_game_and_alert(self):
        self.refresh()
        hit = next(g for g in self.get("epic_popular")["items"] if g["name"] == "Epic Hit")
        body = {"appid": hit["appid"], "country": "EG", "mode": "target", "target": 25, "target_currency": "USD"}
        self.epic.prices = {"c": {"currency": "USD", "final": 2999, "initial": 5999, "discount": 50}}
        self.assertEqual(self.api.dispatch("POST", "/api/watchlist", {}, body)[0], 200)
        self.assertEqual(self.api.dispatch("POST", "/api/watchlist", {}, body)[0], 409)
        self.epic.prices["c"] = {"currency": "USD", "final": 2400, "initial": 5999, "discount": 60}
        self.e.check_all(); time.sleep(0.05)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("store.epicgames.com/en-US/p/game-c", self.sent[0])
        self.assertIn("Epic Hit", self.sent[0])
        self.e.check_all(); time.sleep(0.05)
        self.assertEqual(len(self.sent), 1)    # no repeat

    def test_epic_currency_follows_epic_not_steam(self):
        self.refresh()
        hit = next(g for g in self.get("epic_popular")["items"] if g["name"] == "Epic Hit")
        self.epic.prices = {"c": {"currency": "EUR", "final": 2999, "initial": 2999, "discount": 0}}
        ok = {"appid": hit["appid"], "country": "EG", "mode": "target", "target": 20, "target_currency": "EUR"}
        self.assertEqual(self.api.dispatch("POST", "/api/watchlist", {}, ok)[0], 200)
        bad = dict(ok, country="US", target_currency="GBP")
        self.epic.prices = {"c": {"currency": "USD", "final": 2999, "initial": 2999, "discount": 0}}
        self.assertEqual(self.api.dispatch("POST", "/api/watchlist", {}, bad)[0], 400)

    def test_watch_free_game_when_it_becomes_free(self):
        self.refresh()
        soon = next(g for g in self.get("epic_free")["items"] if g["name"] == "Free Soon")
        self.epic.prices = {"b": {"currency": "USD", "final": 3999, "initial": 3999, "discount": 0}}
        self.api.dispatch("POST", "/api/watchlist", {}, {"appid": soon["appid"], "country": "EG", "mode": "target", "target": 1, "target_currency": "USD"})
        self.epic.prices["b"] = {"currency": "USD", "final": 0, "initial": 3999, "discount": 100}
        self.e.check_all(); time.sleep(0.05)
        self.assertEqual(len(self.sent), 1)

    def test_epic_failure_is_reported_not_hidden(self):
        self.refresh()
        hit = next(g for g in self.get("epic_popular")["items"] if g["name"] == "Epic Hit")
        self.epic.prices = {"c": {"currency": "USD", "final": 2999, "initial": 5999, "discount": 50}}
        self.api.dispatch("POST", "/api/watchlist", {}, {"appid": hit["appid"], "country": "EG", "mode": "any_drop"})
        self.epic.fail = True
        self.e.check_all()
        self.assertIn("epic down", self.e.db.one("SELECT error FROM watchlist")["error"])
        self.refresh()
        self.assertIn("epic down", self.e.db.setting("epic_error:EG"))

    def test_status_is_per_store(self):
        self.refresh(); self.e.refresh_catalog("EG")
        s = lambda store: self.api.dispatch("GET", "/api/status", {"country": "EG", "store": store}, None)[1]
        self.assertTrue(s("epic")["catalog_at"] and s("steam")["catalog_at"])


if __name__ == "__main__":
    unittest.main()
