"""Epic Games Store client.

Epic has no public API. This uses the same two unauthenticated endpoints the Epic Games website calls:
  * freeGamesPromotions  (static JSON; weekly free games)
  * the storefront GraphQL searchStore query (catalog, search, prices)
Both are unofficial and can change or block clients without notice, so every parser is tolerant and every
failure becomes a SourceError that the UI shows. The honest User-Agent is deliberately kept."""
from datetime import datetime, timezone

from .steam import SourceError

FREE_URL = "https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions"
GRAPHQL = "https://store.epicgames.com/graphql"
CATEGORY = "games/edition/base|bundles/games|editors"   # full games, not add-ons

QUERY = """query searchStoreQuery($allowCountries:String,$category:String,$count:Int,$country:String!,$keywords:String,$locale:String,$namespace:String,$sortBy:String,$sortDir:String,$start:Int,$onSale:Boolean){Catalog{searchStore(allowCountries:$allowCountries,category:$category,count:$count,country:$country,keywords:$keywords,locale:$locale,namespace:$namespace,sortBy:$sortBy,sortDir:$sortDir,start:$start,onSale:$onSale){elements{title id namespace description effectiveDate keyImages{type url}seller{name}productSlug urlSlug catalogNs{mappings(pageType:"productHome"){pageSlug pageType}}offerMappings{pageSlug pageType}price(country:$country){totalPrice{discountPrice originalPrice currencyCode currencyInfo{decimals}}}promotions(category:$category){promotionalOffers{promotionalOffers{startDate endDate discountSetting{discountType discountPercentage}}}upcomingPromotionalOffers{promotionalOffers{startDate endDate discountSetting{discountType discountPercentage}}}}}paging{count total}}}}"""

IMAGE_PREFERENCE = ("OfferImageWide", "DieselStoreFrontWide", "featuredMedia", "Thumbnail", "OfferImageTall", "DieselStoreFrontTall")


def iso_ts(text):
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp())
    except (AttributeError, ValueError):
        return None


def _image(el):
    images = {i.get("type"): i.get("url") for i in el.get("keyImages") or [] if i.get("url")}
    for t in IMAGE_PREFERENCE:
        if t in images:
            return images[t]
    return next(iter(images.values()), None)


def _slug(el):
    cands = []
    for m in el.get("offerMappings") or []:
        if m.get("pageType") == "productHome":
            cands.append(m.get("pageSlug"))
    for m in ((el.get("catalogNs") or {}).get("mappings") or []):
        cands.append(m.get("pageSlug"))
    cands += [el.get("productSlug"), el.get("urlSlug")]
    for c in cands:
        if c and isinstance(c, str):
            return c.split("/")[0]
    return None


def _price(el):
    tp = (((el.get("price") or {}).get("totalPrice")) or None)
    if not tp or not tp.get("currencyCode"):
        return None
    dec = (tp.get("currencyInfo") or {}).get("decimals", 2)
    scale = 10 ** (2 - dec) if dec <= 2 else 1 / 10 ** (dec - 2)
    final, initial = round(tp["discountPrice"] * scale), round(tp["originalPrice"] * scale)
    discount = round(100 * (1 - final / initial)) if initial > 0 and final < initial else 0
    return {"currency": tp["currencyCode"], "final": final, "initial": max(initial, final), "discount": discount}


def _free_windows(el):
    """('now'|'upcoming', start_ts, end_ts) for 100%-off promotions. Epic reports 100% off as discountPercentage 0."""
    out = []
    promos = el.get("promotions") or {}
    for kind, key in (("now", "promotionalOffers"), ("upcoming", "upcomingPromotionalOffers")):
        for group in promos.get(key) or []:
            for o in group.get("promotionalOffers") or []:
                if (o.get("discountSetting") or {}).get("discountPercentage") == 0:
                    out.append((kind, iso_ts(o.get("startDate")), iso_ts(o.get("endDate"))))
    return out


def normalize(el):
    """One Epic catalog element -> our row, or None when it can't be identified."""
    if not el.get("id") or not el.get("namespace") or not el.get("title"):
        return None
    eff = iso_ts(el.get("effectiveDate"))
    return {
        "external": "%s:%s" % (el["namespace"], el["id"]), "name": el["title"], "image": _image(el),
        "slug": _slug(el), "developer": (el.get("seller") or {}).get("name"),
        "description": el.get("description") or "", "release_ts": eff,
        "release_date": datetime.fromtimestamp(eff, timezone.utc).strftime("%d %b, %Y").lstrip("0") if eff else None,
        "price": _price(el), "free": _free_windows(el),
    }


class Epic:
    def __init__(self, http):
        self.http = http

    @staticmethod
    def locale(country):
        return "en-US"

    def _search(self, country, **vars):
        variables = {"allowCountries": country, "country": country, "locale": "en-US", "category": CATEGORY,
                     "count": 40, "start": 0}
        for k, v in vars.items():
            if v is None:
                variables.pop(k, None)   # explicit None removes a default (e.g. no category filter)
            else:
                variables[k] = v
        data = self.http.json(GRAPHQL, payload={"query": QUERY, "variables": variables})
        if data.get("errors") and not (data.get("data") or {}).get("Catalog"):
            raise SourceError("Epic Games rejected the request")
        store = (((data.get("data") or {}).get("Catalog") or {}).get("searchStore")) or {}
        return [r for r in (normalize(e) for e in store.get("elements") or []) if r], (store.get("paging") or {}).get("total", 0)

    def browse(self, country, pages=1, **vars):
        rows = []
        for i in range(pages):
            page, total = self._search(country, start=i * 40, **vars)
            rows += page
            if len(rows) >= total or not page:
                break
        return rows

    def search(self, country, term):
        return self.browse(country, keywords=term, sortBy="relevancy", sortDir="DESC")

    def free(self, country):
        """Rows for current and upcoming free games, each carrying row['free'] windows."""
        d = self.http.json(FREE_URL, {"locale": "en-US", "country": country, "allowCountries": country})
        els = ((((d.get("data") or {}).get("Catalog") or {}).get("searchStore")) or {}).get("elements")
        if els is None:
            raise SourceError("Epic Games free games list was not in the expected format")
        rows = [r for r in (normalize(e) for e in els) if r and r["free"]]
        return rows

    def offer_prices(self, offers, country):
        """offers: {key: (namespace, offer_id)} -> {key: price dict or None}. Keys Epic didn't return are omitted."""
        out, by_ns = {}, {}
        for key, (ns, oid) in offers.items():
            by_ns.setdefault(ns, {})[oid] = key
        for ns, ids in by_ns.items():
            rows, _ = self._search(country, namespace=ns, category=None)
            for r in rows:
                oid = r["external"].split(":", 1)[1]
                if oid in ids:
                    out[ids[oid]] = r["price"]
        return out
