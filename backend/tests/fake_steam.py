"""Test-only stand-in for Steam's endpoints, shaped like the real responses.
Used by UI verification (never shipped in the app). Game names are obviously fake."""
import html
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

GAMES = []
for i in range(60):
    pct = [0, 0, 50, 75, 0, 33][i % 6]
    base = 1999 + (i * 137) % 5000
    GAMES.append({"id": 1000 + i, "name": "Fixture Game %02d" % (i + 1), "base": base, "pct": pct,
                  "rev": 40 + (i * 7) % 58, "n": 500 + (60 - i) * 3100 if i % 9 else 12})


def row(g, cc):
    final = round(g["base"] * (100 - g["pct"]) / 100)
    mult = 150 if cc == "jp" else 1
    disc = ('<div class="discount_block search_discount_block" data-price-final="%d" data-discount="%d">'
            '<div class="discount_pct">-%d%%</div><div class="discount_prices"><div class="discount_original_price">$%.2f</div>'
            '<div class="discount_final_price">$%.2f</div></div></div>' % (final * mult, g["pct"], g["pct"], g["base"] / 100, final / 100)
            if g["pct"] else '<div class="discount_block search_discount_block no_discount" data-price-final="%d" data-discount="0"></div>' % (final * mult))
    return ('<a href="https://store.steampowered.com/app/%d/x/" data-ds-appid="%d" class="search_result_row ds_collapse_flag">'
            '<div class="col search_capsule"><img src="http://127.0.0.1:0/none.jpg"></div>'
            '<div class="col search_name ellipsis"><span class="title">%s</span></div>'
            '<div class="col search_released responsive_secondrow">%d Mar, %d</div>'
            '<div class="col search_reviewscore responsive_secondrow"><span class="search_review_summary positive" '
            'data-tooltip-html="Very Positive&lt;br&gt;%d%% of the %s user reviews for this game are positive."></span></div>'
            '<div class="col search_price_discount_combined responsive_secondrow">%s</div></a>'
            % (g["id"], g["id"], html.escape(g["name"]), 1 + g["id"] % 27, 2015 + g["id"] % 10, g["rev"], format(g["n"], ","), disc))


EPIC = []
for i in range(30):
    EPIC.append({"id": "off%02d" % i, "ns": "ns%02d" % i, "title": "Epic Fixture %02d" % (i + 1), "orig": 1999 + (i * 211) % 6000,
                 "pct": [0, 30, 0, 60, 50][i % 5], "eff": "20%02d-0%d-1%dT00:00:00.000Z" % (15 + i % 10, 1 + i % 9, i % 10)})


def epic_el(e, cc, promo=None):
    cur = "EGP" if cc == "EG" else "USD"
    orig = e["orig"] * (50 if cc == "EG" else 1)
    final = 0 if promo and promo[0] == "now" else round(orig * (100 - e["pct"]) / 100)
    win = lambda a, b: [{"promotionalOffers": [{"startDate": a, "endDate": b, "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 0}}]}]
    return {"title": e["title"], "id": e["id"], "namespace": e["ns"], "description": "Fixture description for " + e["title"],
            "effectiveDate": e["eff"], "keyImages": [{"type": "OfferImageWide", "url": "http://127.0.0.1:0/x.jpg"}],
            "seller": {"name": "Fixture Studio"}, "catalogNs": {"mappings": [{"pageSlug": e["id"] + "-slug", "pageType": "productHome"}]},
            "price": {"totalPrice": {"discountPrice": final, "originalPrice": orig, "currencyCode": cur, "currencyInfo": {"decimals": 2}}},
            "promotions": {"promotionalOffers": win("2020-01-01T00:00:00.000Z", "2099-01-02T15:00:00.000Z") if promo and promo[0] == "now" else [],
                           "upcomingPromotionalOffers": win("2098-01-01T00:00:00.000Z", "2098-01-08T00:00:00.000Z") if promo and promo[0] == "upcoming" else []}}


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        v = json.loads(self.rfile.read(n))["variables"]; cc = v.get("country", "US")
        els = EPIC
        if v.get("namespace"): els = [e for e in els if e["ns"] == v["namespace"]]
        if v.get("keywords"): els = [e for e in els if v["keywords"].lower() in e["title"].lower()]
        if v.get("onSale"): els = [e for e in els if e["pct"]]
        if v.get("sortBy") == "releaseDate": els = sorted(els, key=lambda e: e["eff"], reverse=True)
        s, c = v.get("start", 0), v.get("count", 40)
        data = {"data": {"Catalog": {"searchStore": {"elements": [epic_el(e, cc, ("now",) if e["id"] in ("off00", "off01") else None) for e in els[s:s + c]], "paging": {"count": c, "total": len(els)}}}}}
        self.send(data)

    def log_message(self, *a): pass

    def send(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        cc = q.get("cc", "us")
        if u.path == "/freeGamesPromotions":
            c = q.get("country", "US").upper()
            els = [epic_el(EPIC[0], c, ("now",)), epic_el(EPIC[1], c, ("now",)), epic_el(EPIC[2], c, ("upcoming",)), epic_el(EPIC[3], c, ("upcoming",))]
            return self.send({"data": {"Catalog": {"searchStore": {"elements": els}}}})
        if u.path == "/search/results/":
            gs = list(GAMES)
            if q.get("term"): gs = [g for g in gs if q["term"].lower() in g["name"].lower()]
            if q.get("specials"): gs = [g for g in gs if g["pct"]]
            if q.get("sort_by") == "Reviews_DESC": gs = sorted(gs, key=lambda g: -g["rev"])
            if q.get("filter") == "popularnew": gs = gs[::-1]
            s, c = int(q.get("start", 0)), int(q.get("count", 50))
            return self.send({"success": 1, "total_count": len(gs), "start": s, "results_html": "".join(row(g, cc) for g in gs[s:s + c])})
        if u.path == "/api/appdetails":
            out = {}
            for a in q["appids"].split(","):
                g = next((x for x in GAMES if x["id"] == int(a)), None)
                if not g and q.get("filters") == "price_overview" and int(a) in (1091500, 1245620):
                    g = {"base": 1999, "pct": 0}
                if not g: out[a] = {"success": False}; continue
                final = round(g["base"] * (100 - g["pct"]) / 100) * (150 if cc == "jp" else 1)
                price = {"currency": "JPY" if cc == "jp" else "USD", "initial": g["base"] * (150 if cc == "jp" else 1), "final": final, "discount_percent": g["pct"]}
                if q.get("filters") == "price_overview": out[a] = {"success": True, "data": {"price_overview": price}}
                else: out[a] = {"success": True, "data": {"name": g["name"], "type": "game", "is_free": False, "short_description": "A fixture description used only for UI verification.", "header_image": "x", "release_date": {"date": "9 Dec, 2020"}, "developers": ["Fixture Studio"], "genres": [{"description": "RPG"}], "price_overview": price}}
            return self.send(out)
        if u.path.startswith("/appreviews/"):
            return self.send({"query_summary": {"total_reviews": 1000, "total_positive": 900}})
        if u.path.endswith("GetGamesByConcurrentPlayers/v1/"):
            return self.send({"response": {"ranks": [{"rank": i + 1, "appid": 1000 + (i * 7) % 60, "concurrent_in_game": 900000 // (i + 1)} for i in range(30)]}})
        if u.path == "/v6/latest/USD":
            return self.send({"result": "success", "rates": {"USD": 1, "EGP": 50.0, "JPY": 150.0}})
        self.send_response(404); self.end_headers()


def start():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % srv.server_address[1]
