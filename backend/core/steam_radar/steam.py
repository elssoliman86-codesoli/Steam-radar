"""Steam data client: stdlib only, per-host rate limiting, retry on 429/5xx."""
import html
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

STORE = "https://store.steampowered.com"
API = "https://api.steampowered.com"


class SourceError(Exception):
    pass


def _ssl_context():
    try:
        import certifi  # bundled in the APK
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


class Http:
    MIN_GAP = {"store.steampowered.com": 1.6, "api.steampowered.com": 0.5,
               "store.epicgames.com": 1.5, "store-site-backend-static.ak.epicgames.com": 1.0}

    def __init__(self):
        self._lock = threading.Lock()
        self._next = {}
        self._ctx = _ssl_context()

    def _wait(self, host):
        with self._lock:
            t = time.monotonic()
            at = max(t, self._next.get(host, 0))
            self._next[host] = at + self.MIN_GAP.get(host, 0.2)
        time.sleep(max(0, at - t))

    def json(self, url, params=None, payload=None):
        """GET, or POST of a JSON payload. Retries 429/5xx, raises SourceError with a readable reason."""
        if params:
            url += "?" + urllib.parse.urlencode(params)
        host = urllib.parse.urlparse(url).netloc
        body = json.dumps(payload).encode() if payload is not None else None
        headers = {"User-Agent": "SteamRadar/1.0"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        last = None
        for attempt in range(3):
            self._wait(host)
            req = urllib.request.Request(url, data=body, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=20, context=self._ctx) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                last = "rate limited by %s" % host if e.code == 429 else "%s returned HTTP %s" % (host, e.code)
                if e.code != 429 and e.code < 500:
                    break
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                last = "cannot reach %s (%s)" % (host, getattr(e, "reason", e))
            except ValueError:
                last = "%s returned invalid data" % host
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
        raise SourceError(last)


class Resp:
    def __init__(self, status, headers, text, url):
        self.status, self.headers, self.text, self.url = status, headers, text, url

    def json(self):
        try:
            return json.loads(self.text)
        except ValueError:
            raise SourceError("the server returned invalid data") from None


def _request(self, url, method="GET", headers=None, form=None, payload=None):
    """Like json(), but returns the status, headers and final URL and does not raise on HTTP 4xx/5xx.
    Used for logged-in requests where the status code is part of the answer."""
    host = urllib.parse.urlparse(url).netloc
    data, hdrs = None, {"User-Agent": "SteamRadar/1.0"}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
    elif payload is not None:
        data = json.dumps(payload).encode()
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    self._wait(host)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25, context=self._ctx) as r:
            return Resp(r.status, r.headers, r.read().decode("utf-8", "replace"), r.geturl())
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.headers, e.read().decode("utf-8", "replace"), url)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError("cannot reach %s (%s)" % (host, getattr(e, "reason", e))) from None


Http.request = _request


def money_to_cents(text):
    """'$1,299.99' / '1.299,99€' / '¥ 7,480' -> minor units (x100, as Steam reports)."""
    s = re.sub(r"[^\d.,]", "", text or "").strip(".,")
    if not s:
        return None
    m = re.search(r"[.,](\d{1,2})$", s)
    if m:
        whole = re.sub(r"[.,]", "", s[:m.start()]) or "0"
        return int(whole) * 100 + int(m.group(1).ljust(2, "0"))
    return int(re.sub(r"[.,]", "", s)) * 100


def parse_date(text):
    for fmt in ("%d %b, %Y", "%b %d, %Y", "%b %Y"):
        try:
            return int(datetime.strptime(text, fmt).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            pass
    return None


_ROW = re.compile(r'<a\b[^>]*search_result_row.*?</a>', re.S)


def _find(pattern, s):
    m = re.search(pattern, s, re.S)
    return html.unescape(m.group(1)).strip() if m else None


def parse_search_html(markup):
    out = []
    for row in _ROW.findall(markup or ""):
        appid = _find(r'data-ds-appid="(\d+)"', row)  # bundles have "1,2,3" and are skipped
        name = _find(r'<span class="title">(.*?)</span>', row)
        if not appid or not name:
            continue
        tip = _find(r'data-tooltip-html="([^"]*)"', row) or ""
        rv = re.search(r"(\d+)% of the ([\d,.\s]+) user reviews", tip)
        final = _find(r'data-price-final="(\d+)"', row)
        final = int(final) if final is not None else None
        pct = _find(r'data-discount="(\d+)"', row) or _find(r'discount_pct">\s*-(\d+)%', row)
        orig = money_to_cents(_find(r'discount_original_price">(.*?)</div>', row))
        date = _find(r'search_released[^"]*">(.*?)</div>', row) or None
        out.append({
            "appid": int(appid), "name": name,
            "image": _find(r'<img src="([^"]+)"', row),
            "release_date": date, "release_ts": parse_date(date) if date else None,
            "review_percent": int(rv.group(1)) if rv else None,
            "review_count": int(re.sub(r"\D", "", rv.group(2))) if rv else None,
            "final": final, "initial": orig if orig else final,
            "discount": int(pct) if pct else 0,
        })
    return out


class Steam:
    def __init__(self, http=None):
        self.http = http or Http()

    def search(self, country, start=0, count=100, **filters):
        params = {"infinite": 1, "cc": country.lower(), "l": "english",
                  "category1": 998, "start": start, "count": count}
        params.update(filters)
        data = self.http.json(STORE + "/search/results/", params)
        if not data.get("success"):
            raise SourceError("Steam search did not return results")
        rows = parse_search_html(data.get("results_html"))
        if not rows and data.get("total_count") and start < data["total_count"]:
            raise SourceError("Steam search page format was not recognised")
        return rows

    def prices(self, appids, country):
        """appid -> {currency, final, initial, discount}, or None when Steam has no price."""
        out = {}
        for i in range(0, len(appids), 50):
            chunk = appids[i:i + 50]
            data = self.http.json(STORE + "/api/appdetails", {
                "appids": ",".join(map(str, chunk)), "cc": country.lower(),
                "filters": "price_overview"}) or {}
            for a in chunk:
                e = data.get(str(a))
                if not e or not e.get("success"):
                    continue
                d = e.get("data")
                p = d.get("price_overview") if isinstance(d, dict) else None
                out[a] = {"currency": p["currency"], "final": int(p["final"]),
                          "initial": int(p.get("initial", p["final"])),
                          "discount": int(p.get("discount_percent", 0))} if p else None
        return out

    def details(self, appid):
        data = self.http.json(STORE + "/api/appdetails", {"appids": appid, "l": "english"})
        e = (data or {}).get(str(appid))
        if not e or not e.get("success"):
            raise SourceError("Steam has no details for this app")
        d = e["data"]
        return {
            "name": d.get("name"), "type": d.get("type"), "is_free": bool(d.get("is_free")),
            "description": html.unescape(d.get("short_description") or ""),
            "header": d.get("header_image"),
            "release_date": (d.get("release_date") or {}).get("date"),
            "developers": d.get("developers") or [],
            "genres": [g["description"] for g in d.get("genres") or []],
            "metacritic": (d.get("metacritic") or {}).get("score"),
        }

    def reviews(self, appid):
        d = self.http.json(STORE + "/appreviews/%d" % appid, {
            "json": 1, "language": "all", "purchase_type": "all", "num_per_page": 0})
        q = d.get("query_summary") or {}
        total = q.get("total_reviews")
        if not total:
            return None
        return {"review_count": total, "review_percent": round(100 * q.get("total_positive", 0) / total)}

    def free_package(self, appid, country):
        """Package (sub) id that gets this app for 0 right now, or None. Only a package priced at exactly 0 qualifies."""
        data = self.http.json(STORE + "/api/appdetails", {"appids": appid, "cc": country.lower(), "l": "english"}) or {}
        e = data.get(str(appid))
        if not e or not e.get("success"):
            return None
        for group in (e["data"].get("package_groups") or []):
            for sub in group.get("subs") or []:
                if sub.get("price_in_cents_with_discount") == 0 and sub.get("packageid"):
                    return int(sub["packageid"])
        return None

    def names(self, appids, country="US"):
        """appid -> (name, type) for any apps, 100 per request (public store browse service).
        Apps that are no longer in the store are simply missing from the result."""
        out = {}
        for i in range(0, len(appids), 100):
            chunk = appids[i:i + 100]
            d = self.http.json(API + "/IStoreBrowseService/GetItems/v1/", {"input_json": json.dumps({
                "ids": [{"appid": a} for a in chunk], "context": {"language": "english", "country_code": country},
                "data_request": {"include_basic_info": True}})})
            for item in ((d.get("response") or {}).get("store_items") or []):
                if item.get("appid") and item.get("name"):
                    out[item["appid"]] = (item["name"], item.get("type"))
        return out

    def concurrent(self):
        """Ordered [(appid, players_now)] from Steam Charts."""
        d = self.http.json(API + "/ISteamChartsService/GetGamesByConcurrentPlayers/v1/")
        ranks = (d.get("response") or {}).get("ranks") or []
        return [(r["appid"], r.get("concurrent_in_game")) for r in ranks if r.get("appid")]

    def fx(self):
        d = self.http.json("https://open.er-api.com/v6/latest/USD")
        if d.get("result") != "success":
            raise SourceError("exchange-rate service returned an error")
        return d["rates"]
