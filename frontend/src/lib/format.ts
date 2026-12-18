export function money(cents: number | null | undefined, currency: string | null | undefined): string {
  if (cents == null || !currency) return "—";
  return amount(cents / 100, currency);
}
export function amount(value: number, currency: string): string {
  try {
    return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(value).replace(/^US\$/, "$");
  } catch { return `${value.toFixed(2)} ${currency}`; }
}
export const compact = (n: number | null | undefined) =>
  n == null ? "—" : new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export function ago(ts: number | null | undefined, now = Date.now() / 1000): string {
  if (!ts) return "never";
  const s = Math.max(0, now - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}
export const dateTime = (ts: number) => new Date(ts * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** Freshness of a price timestamp: fresh = under 3h, aging = under 24h, stale = older. */
export function freshness(ts: number | null | undefined, now = Date.now() / 1000): "fresh" | "aging" | "stale" | "none" {
  if (!ts) return "none";
  const s = now - ts;
  return s < 3 * 3600 ? "fresh" : s < 24 * 3600 ? "aging" : "stale";
}

type Listing = { store: "steam" | "epic"; appid: number; slug?: string | null; name: string };
export const storeUrl = (g: Listing, cc: string) => g.store === "epic"
  ? (g.slug ? `https://store.epicgames.com/en-US/p/${g.slug}` : `https://store.epicgames.com/en-US/browse?q=${encodeURIComponent(g.name)}`)
  : `https://store.steampowered.com/app/${g.appid}/?cc=${cc.toLowerCase()}`;
export const storeName = (store: "steam" | "epic") => (store === "epic" ? "Epic Games Store" : "Steam Store");
export const historyUrl = (g: Listing) => g.store === "epic"
  ? `https://isthereanydeal.com/search/?q=${encodeURIComponent(g.name)}`
  : `https://steamdb.info/app/${g.appid}/`;
export const historyName = (store: "steam" | "epic") => (store === "epic" ? "IsThereAnyDeal" : "SteamDB");
export const when = (ts: number | null | undefined) => ts ? new Date(ts * 1000).toLocaleString(undefined, { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "";
export const cover = (g: { appid: number; store?: string; image?: string | null }) =>
  g.store === "epic" ? (g.image ?? "") : `https://cdn.cloudflare.steamstatic.com/steam/apps/${g.appid}/header.jpg`;

export function ratingLabel(pct: number | null, count: number | null): string | null {
  if (pct == null || !count) return null;
  return `${pct}% · ${compact(count)} reviews`;
}
