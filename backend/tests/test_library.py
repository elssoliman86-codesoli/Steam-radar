import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "core"))
sys.path.insert(0, os.path.dirname(__file__))
from steam_radar.accounts import SignedOut, SteamAccount, EpicAccount, parse_cookies
from steam_radar.library import RETRY_EVERY
from steam_radar.steam import SourceError, Resp
from test_core import Base
from test_epic import FakeEpic

FREE_APP = 555001
PAID_APP = 555002


class World:
    """What the pretend accounts and stores say."""
    def __init__(self):
        self.signed = {"steam": True, "epic": True}
        self.owned = {111, 222, 333}
        self.claim_ok = True
        self.claim_calls = []
        self.live_final = 0
        self.package = 7001
        self.epic_items = [("nsA", "cid1"), ("nsB", "cid2")]


class FakeSteamAcct:
    def __init__(self, w): self.w = w
    def verify(self):
        if not self.w.signed["steam"]: raise SignedOut("Steam sign-in expired")
        return {"display": "Steam 7656"}
    def owned(self):
        if not self.w.signed["steam"]: raise SignedOut("Steam sign-in expired")
        return sorted(self.w.owned)
    def claim(self, pkg):
        self.w.claim_calls.append(pkg)
        if self.w.claim_ok:
            self.w.owned.add(FREE_APP)
            return True, ""
        return False, "Steam refused"


class FakeEpicAcct:
    def __init__(self, w): self.w, self.tokens = w, {"access_token": "x"}
    def verify(self):
        if not self.w.signed["epic"]: raise SignedOut("Epic sign-in expired")
        return {"display": "Epic Tester"}
    def library(self):
        if not self.w.signed["epic"]: raise SignedOut("Epic sign-in expired")
        return list(self.w.epic_items)
    def title(self, ns, cid):
        return "Epic Game %s" % cid, "http://img/" + cid, True


class LibBase(Base):
    def setUp(self):
        super().setUp()
        self.w = World()
        self.e.steam.names = lambda ids, country="US": {a: ("Steam Game %d" % a, 4 if a == 333 else 0) for a in ids}
        self.e.steam.free_package = lambda appid, country: self.w.package
        live = self.e.steam.prices
        self.e.steam.prices = lambda ids, country: {a: {"currency": "USD", "final": self.w.live_final, "initial": 1999, "discount": 100}
                                                    for a in ids}
        self.e.steam.reviews = lambda appid: None
        self.e.epic = FakeEpic()
        lib = self.e.library
        lib.steam_factory = lambda cookies: FakeSteamAcct(self.w)
        lib.epic_factory = lambda cookies, tokens: FakeEpicAcct(self.w)
        self.e.ensure_catalog = lambda *a, **k: False       # the tests seed the catalog themselves

    def tearDown(self):
        for t in list(self.e.library.threads.values()):
            t.join(5)
        super().tearDown()

    def connect(self, store):
        self.e.library.connect(store, "sessionid=abc; steamLoginSecure=x")
        t = self.e.library.threads.get(store)
        if t: t.join(5)

    def seed_steam_free(self, appid=FREE_APP, final=0, initial=1999, discount=100):
        with self.e.db.tx() as c:
            self.e.upsert_game(c, {"appid": appid, "name": "Free Steam Game %d" % appid})
            self.e.save_price(c, appid, "EG", {"currency": "USD", "final": final, "initial": initial, "discount": discount})
            c.execute("INSERT INTO list_items VALUES ('steam_free','EG',?,1,?)", (appid, int(time.time())))

    def seed_epic_free(self, ns="nsFree", oid="o1", ends=None, initial=2999):
        ends = ends or int(time.time()) + 3600
        with self.e.db.tx() as c:
            appid = self.e.save_epic_row(c, {"external": "%s:%s" % (ns, oid), "name": "Epic Free Game", "image": "http://i",
                                             "release_date": None, "release_ts": None, "slug": "epic-free", "developer": None,
                                             "description": None, "price": {"currency": "USD", "final": 0, "initial": initial, "discount": 100}}, "EG")
            c.execute("INSERT INTO promotions VALUES (?, 'EG', 'now', ?, ?, ?)", (appid, ends - 100, ends, int(time.time())))
        return appid

    def texts(self):
        self.e.deliver()
        return self.sent


class Accounts(LibBase):
    def test_bad_session_is_rejected_and_not_saved(self):
        self.w.signed["steam"] = False
        with self.assertRaises(SignedOut):
            self.e.library.connect("steam", "sessionid=abc")
        self.assertIsNone(self.e.db.one("SELECT * FROM accounts"))

    def test_connect_syncs_library_and_hides_secrets(self):
        self.connect("steam")
        code, out = self.api.dispatch("GET", "/api/accounts", {}, {})
        steam = out["accounts"][0]
        self.assertTrue(steam["connected"])
        self.assertEqual(steam["display"], "Steam 7656")
        self.assertNotIn("cookies", steam)
        self.assertNotIn("sessionid", str(out))
        code, lib = self.api.dispatch("GET", "/api/library", {}, {})
        names = sorted(i["name"] for i in lib["items"])
        self.assertEqual(names, ["Steam Game 111", "Steam Game 222"])     # DLC (type 4) is not listed
        self.assertEqual(lib["counts"], {"steam": 2})
        self.assertTrue(all(i["store"] == "steam" for i in lib["items"]))

    def test_library_merges_both_stores_with_badges_and_filters(self):
        self.connect("steam"); self.connect("epic")
        _, lib = self.api.dispatch("GET", "/api/library", {}, {})
        self.assertEqual(lib["counts"], {"steam": 2, "epic": 2})
        self.assertEqual({i["store"] for i in lib["items"]}, {"steam", "epic"})
        _, only = self.api.dispatch("GET", "/api/library", {"store": "epic"}, {})
        self.assertEqual([i["store"] for i in only["items"]], ["epic", "epic"])
        _, found = self.api.dispatch("GET", "/api/library", {"q": "cid2"}, {})
        self.assertEqual([i["name"] for i in found["items"]], ["Epic Game cid2"])

    def test_game_removed_from_account_leaves_library(self):
        self.connect("steam")
        self.w.owned.discard(222)
        self.e.library.sync("steam")
        _, lib = self.api.dispatch("GET", "/api/library", {}, {})
        self.assertEqual([i["name"] for i in lib["items"]], ["Steam Game 111"])

    def test_sign_out_clears_everything(self):
        self.connect("steam"); self.connect("epic")
        code, out = self.api.dispatch("DELETE", "/api/accounts/steam", {}, {})
        self.assertEqual(code, 200)
        self.assertFalse(out["accounts"][0]["connected"])
        _, lib = self.api.dispatch("GET", "/api/library", {}, {})
        self.assertEqual(lib["counts"], {"epic": 2})
        self.assertIsNone(self.e.db.one("SELECT * FROM accounts WHERE store='steam'"))

    def test_expired_session_is_flagged_and_announced_once(self):
        self.connect("steam")
        self.w.signed["steam"] = False
        for _ in range(2):
            with self.assertRaises(SignedOut):
                self.e.library.sync("steam")
        acc = self.api.dispatch("GET", "/api/accounts", {}, {})[1]["accounts"][0]
        self.assertEqual(acc["status"], "expired")
        self.assertEqual(len([t for t in self.texts() if "sign-in has expired" in t]), 1)
        self.assertEqual(self.e.library.process_free_games(), {"steam": 0, "epic": 0})   # no claiming while signed out

    def test_session_refresh_updates_cookies_and_revives_expired_accounts(self):
        self.connect("steam")
        self.e.library.refresh_session("steam", "sessionid=new")
        self.assertEqual(self.e.db.one("SELECT cookies FROM accounts")["cookies"], "sessionid=new")
        self.e.library.refresh_session("epic", "a=b")                      # no such account: ignored
        self.w.signed["steam"] = False
        with self.assertRaises(SignedOut):
            self.e.library.sync("steam")
        self.w.signed["steam"] = True
        self.e.library.refresh_session("steam", "sessionid=fresh")
        self.assertEqual(self.api.dispatch("GET", "/api/accounts", {}, {})[1]["accounts"][0]["status"], "ok")

    def test_epic_signs_in_with_a_code_and_no_cookies(self):
        seen = []
        class A(FakeEpicAcct):
            def authorize(s, code): seen.append(code)
        self.e.library.epic_factory = lambda cookies, tokens: A(self.w)
        self.e.library.connect("epic", "", "CODE")
        self.assertEqual(seen, ["CODE"])
        with self.assertRaises(SignedOut):
            self.e.library.connect("steam", "", None)

    def test_unknown_store_and_sync_without_account(self):
        self.assertEqual(self.api.dispatch("POST", "/api/accounts/epic/sync", {}, {})[0], 400)
        with self.assertRaises(SourceError):
            self.e.library.connect("gog", "a=b")


class SteamClaims(LibBase):
    def setUp(self):
        super().setUp()
        self.connect("steam")
        self.sent.clear()

    def test_claims_a_free_game_and_adds_it_to_the_library(self):
        self.seed_steam_free()
        self.e.library.process_free_games()
        c = self.e.db.one("SELECT * FROM claims")
        self.assertEqual((c["store"], c["status"], c["appid"]), ("steam", "claimed", FREE_APP))
        self.assertEqual(self.w.claim_calls, [7001])
        row = self.e.db.one("SELECT * FROM library WHERE store='steam' AND appid=?", FREE_APP)
        self.assertEqual(row["source"], "claimed")
        self.assertTrue(any("Claimed for free on Steam" in t for t in self.texts()))

    def test_never_claims_when_the_live_price_is_not_zero(self):
        self.seed_steam_free()
        self.w.live_final = 1999       # the sale ended after the catalog was cached
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])
        self.assertIsNone(self.e.db.one("SELECT * FROM claims"))

    def test_never_claims_partial_discounts_or_free_to_play(self):
        self.seed_steam_free(PAID_APP, final=999, initial=1999, discount=50)
        self.seed_steam_free(PAID_APP + 1, final=0, initial=0, discount=0)       # free to play, not a promotion
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])

    def test_each_game_is_claimed_once(self):
        self.seed_steam_free()
        for _ in range(3):
            self.e.library.process_free_games()
        self.assertEqual(len(self.w.claim_calls), 1)
        self.assertEqual(len(self.texts()), 1)

    def test_already_owned_game_is_not_claimed(self):
        self.seed_steam_free()
        self.w.owned.add(FREE_APP)
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])
        self.assertEqual(self.e.db.one("SELECT status FROM claims")["status"], "owned")
        self.assertEqual(self.texts(), [])

    def test_failure_is_reported_once_and_retried_later_only_a_few_times(self):
        self.seed_steam_free()
        self.w.claim_ok = False
        self.e.library.process_free_games()
        self.assertEqual(self.e.db.one("SELECT status FROM claims")["status"], "failed")
        self.e.library.process_free_games()                      # too soon to retry
        self.assertEqual(len(self.w.claim_calls), 1)
        for _ in range(4):
            self.e.db.run("UPDATE claims SET updated_at=updated_at-?", RETRY_EVERY + 5)
            self.e.library.process_free_games()
        self.assertEqual(len(self.w.claim_calls), 3)             # gives up after three attempts
        self.assertEqual(len([t for t in self.texts() if "could not be claimed" in t]), 1)

    def test_a_claim_that_steam_does_not_confirm_is_a_failure(self):
        self.seed_steam_free()
        self.w.claim_ok = True
        orig = FakeSteamAcct.claim
        FakeSteamAcct.claim = lambda s, p: (True, "")           # says OK but the game never appears
        try:
            self.e.library.process_free_games()
        finally:
            FakeSteamAcct.claim = orig
        self.assertEqual(self.e.db.one("SELECT status FROM claims")["status"], "failed")
        self.assertIsNone(self.e.db.one("SELECT * FROM library WHERE appid=?", FREE_APP))

    def test_no_free_package_is_a_failure_not_a_purchase(self):
        self.seed_steam_free()
        self.w.package = None
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])
        self.assertEqual(self.e.db.one("SELECT status FROM claims")["status"], "failed")

    def test_auto_claim_can_be_turned_off(self):
        self.seed_steam_free()
        code, out = self.api.dispatch("PUT", "/api/accounts/steam", {}, {"auto_claim": False})
        self.assertFalse(out["accounts"][0]["auto_claim"])
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])

    def test_tick_runs_from_the_background_check(self):
        self.seed_steam_free()
        self.e.check_if_due()
        self.assertEqual(self.w.claim_calls, [7001])


class EpicClaims(LibBase):
    def setUp(self):
        super().setUp()
        self.connect("epic")
        self.sent.clear()

    def test_free_epic_game_is_queued_once_and_announced(self):
        appid = self.seed_epic_free()
        for _ in range(3):
            self.e.library.process_free_games()
        pending = self.e.library.pending_epic_claims()
        self.assertEqual([(p["appid"], p["title"]) for p in pending], [(appid, "Epic Free Game")])
        self.assertIn("store.epicgames.com", pending[0]["url"])
        self.assertEqual(len([t for t in self.texts() if "Free on Epic Games" in t]), 1)

    def test_game_already_in_the_account_is_not_queued(self):
        self.seed_epic_free(ns="nsA", oid="o9")       # same namespace as a game that is already in the library
        self.e.library.process_free_games()
        self.assertEqual(self.e.library.pending_epic_claims(), [])

    def test_ended_offer_is_dropped(self):
        self.seed_epic_free(ends=int(time.time()) + 3600)
        self.e.library.process_free_games()
        past = int(time.time()) - 5
        self.e.db.run("UPDATE claims SET window_end=?", past)
        self.e.db.run("UPDATE promotions SET ends_at=?", past)
        self.e.library.process_free_games()
        self.assertEqual(self.e.library.pending_epic_claims(), [])
        self.assertEqual(self.e.db.one("SELECT status FROM claims")["status"], "expired")

    def test_result_from_the_app_lands_in_the_library(self):
        self.seed_epic_free()
        self.e.library.process_free_games()
        cid = self.e.library.pending_epic_claims()[0]["id"]
        self.e.library.claim_result(cid, "failed", "captcha")    # a captcha is not final: the user can try again
        self.assertEqual(len(self.e.library.pending_epic_claims()), 1)
        self.e.library.claim_result(cid, "claimed", "")
        self.assertEqual(self.e.library.pending_epic_claims(), [])
        _, lib = self.api.dispatch("GET", "/api/library", {"store": "epic", "q": "Epic Free"}, {})
        self.assertEqual([(i["name"], i["source"]) for i in lib["items"]], [("Epic Free Game", "claimed")])
        self.assertEqual(len([t for t in self.texts() if "Claimed for free on Epic" in t]), 1)
        self.e.library.claim_result(cid, "claimed", "")          # repeating a result changes nothing
        self.assertEqual(len([t for t in self.texts() if "Claimed for free on Epic" in t]), 1)

    def test_bad_results_are_refused(self):
        with self.assertRaises(SourceError):
            self.e.library.claim_result(999, "claimed")
        self.seed_epic_free()
        self.e.library.process_free_games()
        with self.assertRaises(SourceError):
            self.e.library.claim_result(self.e.library.pending_epic_claims()[0]["id"], "hacked")


class AddToLibrary(LibBase):
    def game(self, appid=FREE_APP):
        with self.e.db.tx() as c:
            self.e.upsert_game(c, {"appid": appid, "name": "Some Game"})
            self.e.save_price(c, appid, "EG", {"currency": "USD", "final": 1999, "initial": 1999, "discount": 0})
        return appid

    def test_button_adds_a_free_steam_game_at_once(self):
        self.connect("steam"); self.game()
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {"country": "EG"})
        self.assertEqual((code, out["status"]), (200, "claimed"))
        self.assertEqual(self.w.claim_calls, [7001])
        _, g = self.api.dispatch("GET", "/api/games/%d" % FREE_APP, {"country": "EG"}, {})
        self.assertTrue(g["game"]["owned"])
        self.assertEqual(self.texts(), [])                      # the person just pressed the button; no notification needed

    def test_game_missing_from_steams_price_api_is_found_in_the_free_list(self):
        """Seen on a real phone: at 100% off Steam's price API can omit the game, so it looked 'not free'."""
        self.connect("steam"); self.game()
        self.e.steam.prices = lambda ids, country: {a: None for a in ids}
        self.e.steam_currency = lambda country: "USD"
        self.e.steam.search = lambda country, start=0, count=100, **f: [
            {"appid": FREE_APP, "name": "Some Game", "final": 0, "initial": 1999, "discount": 100}] if f.get("maxprice") == "free" else []
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {"country": "EG"})
        self.assertEqual((code, out["status"]), (200, "claimed"))
        self.e.steam.search = lambda country, start=0, count=100, **f: []                # and not when it is really paid
        self.assertEqual(self.api.dispatch("POST", "/api/games/%d/claim" % (FREE_APP + 1), {}, {})[0], 400)

    def test_button_refuses_when_not_free_not_signed_in_or_expired(self):
        self.game()
        self.assertEqual(self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {})[0], 400)   # not signed in
        self.connect("steam")
        self.w.live_final = 1999
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {})
        self.assertEqual(code, 400)
        self.assertIn("isn't free", out["error"])
        self.assertEqual(self.w.claim_calls, [])
        self.w.live_final = 0
        self.w.signed["steam"] = False
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {})
        self.assertEqual(code, 400)
        self.assertIn("expired", out["error"])

    def test_button_reports_a_steam_failure(self):
        self.connect("steam"); self.game()
        self.w.claim_ok = False
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % FREE_APP, {}, {})
        self.assertEqual(code, 502)
        self.assertIn("refused", out["error"])

    def test_epic_button_hands_the_claim_to_the_app(self):
        self.connect("epic")
        appid = self.seed_epic_free()
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})
        self.assertEqual(code, 400)                             # a plain browser cannot run Epic's checkout
        self.e.device = True
        code, out = self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})
        self.assertEqual((code, out["status"]), (200, "needs_app"))
        self.assertEqual([p["id"] for p in self.e.library.pending_epic_claims()], [out["claim_id"]])
        again = self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})[1]
        self.assertEqual(again["claim_id"], out["claim_id"])    # pressing twice does not duplicate
        self.e.library.claim_result(out["claim_id"], "claimed", "")
        _, g = self.api.dispatch("GET", "/api/games/%d" % appid, {"country": "EG"}, {})
        self.assertTrue(g["game"]["owned"])
        self.assertEqual(self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})[1]["status"], "owned")

    def test_epic_free_window_counts_even_if_the_feed_shows_no_normal_price(self):
        self.connect("epic"); self.e.device = True
        appid = self.seed_epic_free(initial=0)       # seen in the wild: the feed reports 0 for the normal price
        out = self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})[1]
        self.assertEqual(out["status"], "needs_app")
        self.e.library.process_free_games()
        self.assertEqual(len(self.e.library.pending_epic_claims()), 1)

    def test_steam_free_section_lists_only_real_giveaways(self):
        self.seed_steam_free()
        self.seed_steam_free(PAID_APP, final=999, initial=1999, discount=50)
        _, out = self.api.dispatch("GET", "/api/games", {"section": "steam_free", "country": "EG"}, {})
        self.assertEqual([g["appid"] for g in out["items"]], [FREE_APP])

    def test_epic_button_refuses_a_game_that_is_not_free(self):
        self.connect("epic"); self.e.device = True
        with self.e.db.tx() as c:
            appid = self.e.save_epic_row(c, {"external": "nsP:o2", "name": "Paid", "image": None, "release_date": None, "release_ts": None,
                                             "slug": "paid", "developer": None, "description": None,
                                             "price": {"currency": "USD", "final": 2999, "initial": 2999, "discount": 0}}, "EG")
        self.assertEqual(self.api.dispatch("POST", "/api/games/%d/claim" % appid, {}, {"country": "EG"})[0], 400)

    def test_auto_add_needs_an_account_and_claims_when_the_game_turns_free(self):
        self.game()
        self.assertEqual(self.api.dispatch("PUT", "/api/games/%d/auto-add" % FREE_APP, {}, {"enabled": True})[0], 400)
        self.connect("steam")
        self.api.dispatch("PUT", "/api/accounts/steam", {}, {"auto_claim": False})       # the global switch is off
        self.assertTrue(self.api.dispatch("PUT", "/api/games/%d/auto-add" % FREE_APP, {}, {"enabled": True})[1]["auto_add"])
        self.assertTrue(self.api.dispatch("GET", "/api/games/%d" % FREE_APP, {"country": "EG"}, {})[1]["game"]["auto_add"])
        self.w.live_final = 1999                                                           # still paid
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])
        self.w.live_final = 0                                                              # it turns free
        self.sent.clear()
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [7001])
        self.assertTrue(any("Claimed for free on Steam" in t for t in self.texts()))
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [7001])                                       # once

    def test_auto_add_can_be_turned_off(self):
        self.connect("steam"); self.game()
        self.api.dispatch("PUT", "/api/games/%d/auto-add" % FREE_APP, {}, {"enabled": True})
        self.api.dispatch("PUT", "/api/games/%d/auto-add" % FREE_APP, {}, {"enabled": False})
        self.w.live_final = 0
        self.e.library.process_free_games()
        self.assertEqual(self.w.claim_calls, [])

    def test_auto_add_for_epic_queues_the_claim_even_when_global_auto_is_off(self):
        self.connect("epic")
        appid = self.seed_epic_free()
        self.api.dispatch("PUT", "/api/accounts/epic", {}, {"auto_claim": False})
        self.api.dispatch("PUT", "/api/games/%d/auto-add" % appid, {}, {"enabled": True})
        self.e.library.process_free_games()
        self.assertEqual(len(self.e.library.pending_epic_claims()), 1)


class Clients(unittest.TestCase):
    """Real account classes against a scripted HTTP layer."""
    class Http:
        def __init__(self, routes): self.routes, self.calls = routes, []
        def request(self, url, method="GET", headers=None, form=None, payload=None):
            self.calls.append((method, url, headers or {}, form, payload))
            for key, resp in self.routes.items():
                if key in url:
                    return resp(self.calls[-1]) if callable(resp) else resp
            return Resp(404, {}, "", url)

    def test_cookie_parsing(self):
        self.assertEqual(parse_cookies("a=1; b=two=2"), {"a": "1", "b": "two=2"})

    def test_steam_signed_in_and_claim(self):
        cookie = "sessionid=SID; steamLoginSecure=76561198000000000%7C%7Ctoken"
        h = self.Http({"dynamicstore/userdata": Resp(200, {}, '{"rgOwnedApps":[10,20]}', "https://store.steampowered.com/dynamicstore/userdata"),
                       "addfreelicense/77": Resp(200, {}, '{"success":1}', "x")})
        a = SteamAccount(h, cookie)
        self.assertEqual(a.steamid(), "76561198000000000")
        self.assertEqual(a.owned(), [10, 20])
        self.assertEqual(a.claim(77), (True, ""))
        method, url, headers, form, _ = h.calls[-1]
        self.assertEqual((method, form), ("POST", {"ajax": "true", "sessionid": "SID"}))
        self.assertEqual(headers["Cookie"], cookie)

    def test_steam_logged_out_is_detected(self):
        h = self.Http({"userdata": Resp(200, {}, "{}", "https://store.steampowered.com/login/")})
        with self.assertRaises(SignedOut):
            SteamAccount(h, "sessionid=SID").owned()

    def test_steam_claim_refusal(self):
        h = self.Http({"addfreelicense": Resp(200, {}, '{"purchaseresultdetail": 53}', "x")})
        ok, msg = SteamAccount(h, "sessionid=SID").claim(5)
        self.assertFalse(ok)

    def test_epic_token_flow_and_library_paging(self):
        import email.message
        def csrf(call):
            m = email.message.Message(); m["Set-Cookie"] = "XSRF-TOKEN=abc; Path=/"
            return Resp(200, m, "{}", call[1])
        pages = iter([Resp(200, {}, '{"records":[{"namespace":"n1","catalogItemId":"c1","recordType":"APPLICATION"},'
                                   '{"namespace":"ue","catalogItemId":"engine","recordType":"APPLICATION"}],'
                                   '"responseMetadata":{"nextCursor":"NEXT"}}', "x"),
                      Resp(200, {}, '{"records":[{"namespace":"n2","catalogItemId":"c2","recordType":"APPLICATION"}],"responseMetadata":{}}', "x")])
        h = self.Http({"id/api/csrf": csrf,
                       "exchange/generate": Resp(200, {}, '{"code":"EXC"}', "x"),
                       "oauth/token": Resp(200, {}, '{"access_token":"AT","refresh_token":"RT","expires_in":7200,"refresh_expires":99999,'
                                                    '"account_id":"acc","displayName":"Tester"}', "x"),
                       "library/api/public/items": lambda call: next(pages)})
        a = EpicAccount(h, "EPIC_SSO=1")
        self.assertEqual(a.verify(), {"display": "Epic Tester"})
        self.assertEqual(a.library(), [("n1", "c1"), ("n2", "c2")])      # engine content ("ue") is not a game
        token_call = [c for c in h.calls if "oauth/token" in c[1]][0]
        self.assertEqual(token_call[3]["grant_type"], "exchange_code")
        self.assertTrue(token_call[2]["Authorization"].startswith("basic "))
        lib_call = [c for c in h.calls if "library/api" in c[1]][0]
        self.assertEqual(lib_call[2]["Authorization"], "bearer AT")
        self.assertIn("cursor=NEXT", [c for c in h.calls if "library/api" in c[1]][1][1])

    def test_epic_authorization_code_login(self):
        h = self.Http({"oauth/token": Resp(200, {}, '{"access_token":"AT","refresh_token":"RT","expires_in":7200,"refresh_expires":99999,"account_id":"a","displayName":"Me"}', "x")})
        a = EpicAccount(h, "")
        a.authorize("AUTHCODE")
        self.assertEqual(h.calls[0][3], {"grant_type": "authorization_code", "code": "AUTHCODE", "token_type": "eg1"})
        self.assertEqual(a.verify(), {"display": "Epic Me"})

    def test_epic_exchange_code_login(self):
        h = self.Http({"oauth/token": Resp(200, {}, '{"access_token":"AT","expires_in":7200,"account_id":"a","displayName":"Me"}', "x")})
        a = EpicAccount(h, "c=1")
        a.exchange("CODE")
        self.assertEqual(h.calls[0][3]["exchange_code"], "CODE")
        self.assertEqual(a.verify(), {"display": "Epic Me"})
        self.assertEqual(len(h.calls), 1)                                  # no second login needed

    def test_epic_expired_cookies(self):
        h = self.Http({"id/api/csrf": Resp(401, {}, "", "x")})
        with self.assertRaises(SignedOut):
            EpicAccount(h, "EPIC_SSO=1").verify()


if __name__ == "__main__":
    unittest.main()
