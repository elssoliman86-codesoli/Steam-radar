import { locale } from "./i18n";

export function money(cents: number | null | undefined, currency: string | null | undefined): string {
  if (cents == null || !currency) return "—";
  return amount(cents / 100, currency);
}
export function amount(value: number, currency: string): string {
  try {
    return new Intl.NumberFormat(locale(), { style: "currency", currency }).format(value).replace(/^US\$/, "$");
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
export const dateTime = (ts: number) => new Date(ts * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });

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
export const when = (ts: number | null | undefined) => ts ? new Date(ts * 1000).toLocaleString(locale(), { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "";
const EPIC_CDN = /(^|\.)(epicgames\.com|unrealengine\.com)$/;
/** Epic serves images at full size (often megabytes). Its CDN can resize them, which is much quicker on a phone. */
function epicSized(url: string, w: number): string {
  try {
    const u = new URL(url);
    if (!EPIC_CDN.test(u.hostname) || u.search) return url;
    return `${url}?h=${Math.round((w * 9) / 16)}&resize=1&w=${w}&quality=medium`;
  } catch { return url; }
}

/** Every picture that could stand for this game, best and smallest first. The page tries them in order. */
export function coverChain(g: { appid: number; store?: string; image?: string | null }, w = 640): string[] {
  const steam = (name: string) => `https://cdn.cloudflare.steamstatic.com/steam/apps/${g.appid}/${name}`;
  const out: string[] = [];
  if (g.store === "epic") {
    if (g.image) { out.push(epicSized(g.image, w)); out.push(g.image); }
  } else {
    out.push(steam("header.jpg"));
    if (g.image) out.push(g.image);
    out.push(steam("capsule_616x353.jpg"), steam("library_hero.jpg"), steam("capsule_231x87.jpg"));
  }
  return [...new Set(out)];
}
export const cover = (g: { appid: number; store?: string; image?: string | null }) => coverChain(g)[0] ?? "";

export function ratingLabel(pct: number | null, count: number | null): string | null {
  if (pct == null || !count) return null;
  return `${pct}% · ${compact(count)} reviews`;
}
