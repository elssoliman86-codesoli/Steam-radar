"""Signed-in account access for Steam and Epic, using the session the user created in a real login page.
Passwords never reach this code; only the resulting cookies do, and they stay in the local database.
All endpoints are the ones the stores' own websites and well-known open-source tools use. They are unofficial."""
import base64
import json
import re
import urllib.parse

from .db import now
from .steam import API, STORE, SourceError

STEAM_FREE_LICENSE = STORE + "/freelicense/addfreelicense/%d"
STEAM_USERDATA = STORE + "/dynamicstore/userdata?l=english"
EPIC_ID = "https://www.epicgames.com/id/api"
EPIC_OAUTH = "https://account-public-service-prod03.ol.epicgames.com/account/api/oauth/token"
EPIC_LIBRARY = "https://library-service.live.use1a.on.epicgames.com/library/api/public/items"
EPIC_CATALOG = "https://catalog-public-service-prod06.ol.epicgames.com/catalog/api/shared/namespace/%s/bulk/items"
# Epic launcher's public OAuth client, as used by open-source clients such as legendary
EPIC_BASIC = base64.b64encode(b"34a02cf8f4414e29b15921876da36f9a:daafbccc737745039dffe53d94fc76cf").decode()


class SignedOut(SourceError):
    """The saved session is no longer accepted; the user has to sign in again."""


def parse_cookies(header):
    out = {}
    for part in (header or "").split(";"):
        if "=" in part:
            k, v = part.strip().split("=", 1)
            out[k] = v
    return out


class SteamAccount:
    store = "steam"

    def __init__(self, http, cookies):
        self.http, self.cookies = http, cookies
        self.jar = parse_cookies(cookies)

    def _h(self, extra=None):
        return dict({"Cookie": self.cookies, "Referer": STORE + "/", "Origin": STORE}, **(extra or {}))

    def steamid(self):
        raw = urllib.parse.unquote(self.jar.get("steamLoginSecure", ""))
        sid = raw.split("||")[0]
        return sid if re.fullmatch(r"\d{17}", sid) else None

    def userdata(self):
        r = self.http.request(STEAM_USERDATA, headers=self._h())
        if r.status in (401, 403) or "/login" in r.url:
            raise SignedOut("Steam sign-in expired")
        if r.status != 200:
            raise SourceError("Steam returned HTTP %d" % r.status)
        d = r.json()
        if not self.steamid() or "rgOwnedApps" not in d:
            raise SignedOut("Steam sign-in expired")
        return d

    def verify(self):
        d = self.userdata()
        return {"display": "Steam %s" % self.steamid(), "owned": len(d.get("rgOwnedApps") or [])}

    def owned(self):
        return [int(a) for a in self.userdata().get("rgOwnedApps") or []]

    def claim(self, package_id):
        """Ask Steam to add a package priced at 0. Returns (ok, message). The caller confirms ownership afterwards."""
        sid = self.jar.get("sessionid")
        if not sid:
            raise SignedOut("Steam sign-in expired")
        r = self.http.request(STEAM_FREE_LICENSE % package_id, "POST", self._h(), form={"ajax": "true", "sessionid": sid})
        if r.status in (401, 403):
            raise SignedOut("Steam sign-in expired")
        if r.status >= 400:
            return False, "Steam returned HTTP %d" % r.status
        try:
            d = r.json()
        except SourceError:
            return True, ""    # non-JSON success page; ownership check decides
        detail = d.get("purchaseresultdetail")
        if d.get("error") or (isinstance(detail, int) and detail not in (0, 9)):   # 9 = already owned
            return False, str(d.get("error") or "Steam refused (code %s)" % detail)
        return True, ""


class EpicAccount:
    store = "epic"

    def __init__(self, http, cookies, tokens=None):
        self.http, self.cookies, self.tokens = http, cookies, tokens or {}

    def _token_request(self, form):
        r = self.http.request(EPIC_OAUTH, "POST", {"Authorization": "basic " + EPIC_BASIC}, form=dict(form, token_type="eg1"))
        if r.status != 200:
            raise SignedOut("Epic sign-in expired")
        d = r.json()
        t = now()
        self.tokens = {"access_token": d["access_token"], "refresh_token": d.get("refresh_token"),
                       "expires_at": t + int(d.get("expires_in", 0)), "refresh_expires_at": t + int(d.get("refresh_expires", 0)),
                       "account_id": d.get("account_id"), "display": d.get("displayName")}
        return self.tokens

    def authorize(self, code):
        """Sign in with the authorization code Epic's own login page returns (the flow open-source launchers use)."""
        return self._token_request({"grant_type": "authorization_code", "code": code})

    def exchange(self, code):
        """Sign in with a one-time exchange code the app's own login page produced."""
        return self._token_request({"grant_type": "exchange_code", "exchange_code": code})

    def _login_from_cookies(self):
        h = {"Cookie": self.cookies, "Referer": "https://www.epicgames.com/id/login"}
        r = self.http.request(EPIC_ID + "/csrf", headers=h)
        xsrf = None
        for c in (r.headers.get_all("Set-Cookie") or []) if r.headers else []:
            m = re.match(r"XSRF-TOKEN=([^;]+)", c)
            if m:
                xsrf = m.group(1)
        if r.status != 200 or not xsrf:
            raise SignedOut("Epic sign-in expired")
        h = dict(h, Cookie="%s; XSRF-TOKEN=%s" % (self.cookies, xsrf), **{"X-XSRF-TOKEN": xsrf})
        r = self.http.request(EPIC_ID + "/exchange/generate", "POST", h, payload={})
        if r.status != 200:
            raise SignedOut("Epic sign-in expired")
        return self._token_request({"grant_type": "exchange_code", "exchange_code": r.json()["code"]})

    def ensure_token(self):
        t, n = self.tokens, now()
        if t.get("access_token") and t.get("expires_at", 0) > n + 300:
            return t["access_token"]
        if t.get("refresh_token") and t.get("refresh_expires_at", 0) > n + 300:
            try:
                return self._token_request({"grant_type": "refresh_token", "refresh_token": t["refresh_token"]})["access_token"]
            except SignedOut:
                pass
        return self._login_from_cookies()["access_token"]

    def _get(self, url, params=None):
        token = self.ensure_token()
        r = self.http.request(url + ("?" + urllib.parse.urlencode(params) if params else ""), headers={"Authorization": "bearer " + token})
        if r.status in (401, 403):
            raise SignedOut("Epic sign-in expired")
        if r.status != 200:
            raise SourceError("Epic returned HTTP %d" % r.status)
        return r.json()

    def verify(self):
        self.ensure_token()
        return {"display": "Epic %s" % (self.tokens.get("display") or self.tokens.get("account_id") or "account")}

    def library(self):
        """[(namespace, catalogItemId)] for everything on the account that can be a game."""
        records, cursor = [], None
        for _ in range(50):
            d = self._get(EPIC_LIBRARY, {"includeMetadata": "true", **({"cursor": cursor} if cursor else {})})
            records += d.get("records") or []
            cursor = (d.get("responseMetadata") or {}).get("nextCursor")
            if not cursor:
                break
        out = []
        for r in records:
            ns, cid = r.get("namespace"), r.get("catalogItemId")
            if ns and cid and ns != "ue" and r.get("recordType", "APPLICATION") == "APPLICATION":
                out.append((ns, cid))
        return list(dict.fromkeys(out))

    def title(self, namespace, item_id):
        """(title, image, is_game) for one catalog item."""
        d = self._get(EPIC_CATALOG % namespace, {"id": item_id, "includeDLCDetails": "false", "includeMainGameDetails": "false",
                                                  "country": "US", "locale": "en-US"})
        item = d.get(item_id) or {}
        images = {i.get("type"): i.get("url") for i in item.get("keyImages") or [] if i.get("url")}
        image = images.get("DieselGameBox") or images.get("OfferImageWide") or images.get("Thumbnail") or next(iter(images.values()), None)
        cats = [c.get("path") for c in item.get("categories") or []]
        return item.get("title"), image, (not cats) or any(c in ("games", "applications") for c in cats)
