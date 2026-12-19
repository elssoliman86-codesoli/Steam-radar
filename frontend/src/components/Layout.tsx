import { ReactNode, useEffect, useState } from "react";
import { LuCompass, LuEye, LuLibrary, LuRefreshCw, LuSearch, LuSettings, LuX } from "react-icons/lu";
import { ago, freshness } from "../lib/format";
import { go, Route } from "../lib/router";
import { useApp } from "../lib/store";
import { Logo } from "./ui";

const titles: Record<Route["name"], string> = { discover: "Discover Games", section: "Discover Games", game: "Game details", watchlist: "My Watchlist", library: "My Library", settings: "Settings" };

function Status() {
  const { status, statusError, refreshing } = useApp();
  let dot = "bg-dim", text = "Checking prices…", hint = "";
  if (statusError) { dot = "bg-bad"; text = "Server unreachable"; hint = statusError; }
  else if (status) {
    if (refreshing) { dot = "bg-blue animate-pulse"; text = "Updating prices…"; }
    else if (!status.catalog_at) { dot = "bg-bad"; text = "No price data yet"; hint = status.error ?? ""; }
    else {
      const f = freshness(status.catalog_at, status.now);
      dot = f === "fresh" ? "bg-neon" : f === "aging" ? "bg-warn" : "bg-bad";
      text = `Updated ${ago(status.catalog_at, status.now)}`;
      hint = f === "stale" ? "Prices are more than a day old. Press refresh." : status.error ?? "";
    }
  }
  return <span title={hint} className="inline-flex items-center gap-2 text-xs text-muted whitespace-nowrap"><span className={`size-2 rounded-full ${dot}`} />{text}</span>;
}

export default function Layout({ route, children }: { route: Route; children: ReactNode }) {
  const { countries, country, setCountry, refresh, refreshing, watches, query, setQuery, store } = useApp();
  const [draft, setDraft] = useState(query);
  useEffect(() => setDraft(query), [query]);
  useEffect(() => {
    const t = setTimeout(() => { if (draft !== query) { setQuery(draft); if (draft) go("/"); } }, 350);
    return () => clearTimeout(t);
  }, [draft, query, setQuery]);

  const nav = [
    { name: "discover", href: "/", label: "Discover", icon: LuCompass },
    { name: "watchlist", href: "/watchlist", label: "My Watchlist", icon: LuEye, count: watches.length },
    { name: "library", href: "/library", label: "Library", icon: LuLibrary },
  ];
  const active = (n: string) => route.name === n || (n === "discover" && (route.name === "section" || route.name === "game"));
  const showSearch = route.name === "discover" || route.name === "section";

  return (
    <div className="min-h-full lg:pl-60">
      <aside className="hidden lg:flex fixed inset-y-0 left-0 w-60 flex-col border-r border-edge bg-ink px-4 py-5">
        <a href="#/" className="flex items-center gap-3 px-2 mb-8"><Logo size={34} /><span className="font-bold tracking-[.14em] text-[15px]">STEAM RADAR</span></a>
        <nav className="flex flex-col gap-1">
          {nav.map((n) => (
            <a key={n.name} href={`#${n.href}`} aria-current={active(n.name) ? "page" : undefined}
              className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${active(n.name) ? "bg-blue-soft text-white" : "text-muted hover:bg-panel hover:text-fg"}`}>
              <n.icon size={18} />{n.label}
              {n.count ? <span className="ml-auto rounded-md bg-raised px-1.5 text-xs text-muted">{n.count}</span> : null}
            </a>
          ))}
        </nav>
        <a href="#/settings" className={`mt-auto flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${active("settings") ? "bg-blue-soft text-white" : "text-muted hover:bg-panel hover:text-fg"}`}><LuSettings size={18} />Settings</a>
      </aside>

      <header className="sticky top-0 z-30 border-b border-edge bg-ink/95 backdrop-blur supports-[backdrop-filter]:bg-ink/85 pt-[env(safe-area-inset-top)]">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-4 gap-y-2.5 px-4 py-3 lg:px-8">
          <a href="#/" className="flex items-center gap-2.5 lg:hidden"><Logo size={30} /><span className="font-bold tracking-[.1em] text-[13px]">STEAM RADAR</span></a>
          <h1 className="hidden lg:block text-xl font-semibold tracking-tight mr-2">{titles[route.name]}</h1>
          {showSearch && (
            <div className="relative order-last w-full lg:order-none lg:w-auto lg:flex-1 lg:max-w-md">
              <LuSearch size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-dim" />
              <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={store === "epic" ? "Search any Epic game" : "Search any Steam game"} aria-label="Search games"
                className="w-full rounded-xl border border-edge bg-panel py-2.5 pl-10 pr-9 text-sm placeholder:text-dim focus:border-blue focus:outline-none" />
              {draft && <button onClick={() => { setDraft(""); setQuery(""); }} aria-label="Clear search" className="absolute right-2.5 top-1/2 -translate-y-1/2 text-dim hover:text-fg"><LuX size={16} /></button>}
            </div>
          )}
          <div className="ml-auto flex items-center gap-2 sm:gap-3">
            <div className="hidden sm:block"><Status /></div>
            <select aria-label="Country" value={country} onChange={(e) => setCountry(e.target.value)}
              className="max-w-[7.5rem] sm:max-w-[9.5rem] rounded-xl border border-edge bg-panel px-3 py-2 text-sm focus:border-blue focus:outline-none">
              {(countries.length ? countries : [{ code: country, name: country }]).map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
            </select>
            <button onClick={refresh} disabled={refreshing} aria-label="Refresh data" title="Refresh data"
              className="grid size-10 shrink-0 place-items-center rounded-xl border border-edge bg-panel text-muted hover:text-fg disabled:opacity-60"><LuRefreshCw size={16} className={refreshing ? "animate-spin" : ""} /></button>
          </div>
          <div className="w-full sm:hidden -mt-1"><Status /></div>
        </div>
      </header>

      <main className="mx-auto max-w-[1400px] px-4 py-6 pb-28 lg:px-8 lg:pb-12">{children}</main>

      <nav className="lg:hidden fixed inset-x-0 bottom-0 z-30 flex border-t border-edge bg-ink/95 backdrop-blur pb-[env(safe-area-inset-bottom)]">
        {[...nav, { name: "settings", href: "/settings", label: "Settings", icon: LuSettings, count: 0 }].map((n) => (
          <a key={n.name} href={`#${n.href}`} aria-current={active(n.name) ? "page" : undefined}
            className={`relative flex flex-1 flex-col items-center gap-1 py-2.5 text-[11px] font-medium ${active(n.name) ? "text-blue" : "text-muted"}`}>
            <n.icon size={20} />{n.label === "My Watchlist" ? "Watchlist" : n.label}
            {n.count ? <span className="absolute left-1/2 top-1.5 ml-2.5 rounded-full bg-blue px-1.5 text-[10px] text-white">{n.count}</span> : null}
          </a>
        ))}
      </nav>
    </div>
  );
}
