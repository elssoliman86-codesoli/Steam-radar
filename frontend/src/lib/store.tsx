import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api, qs } from "./api";
import type { Country, Game, Status, Store, Watch } from "./types";

interface Toast { id: number; text: string; kind: "ok" | "error" }
interface Ctx {
  countries: Country[]; rates: Record<string, number>;
  country: string; setCountry: (c: string) => void;
  store: Store; setStore: (s: Store) => void;
  status: Status | null; statusError: string | null; refresh: () => Promise<void>; refreshing: boolean;
  version: number;                       // bumps when fresh catalog data lands
  watches: Watch[]; reloadWatches: () => Promise<void>;
  isWatched: (appid: number, country?: string) => boolean;
  watchTarget: { game: Pick<Game, "appid" | "name" | "image"> & { store?: Store }; edit?: Watch } | null;
  openWatch: (game: Pick<Game, "appid" | "name" | "image"> & { store?: Store }, edit?: Watch) => void; closeWatch: () => void;
  toasts: Toast[]; toast: (text: string, kind?: "ok" | "error") => void;
  query: string; setQuery: (q: string) => void;
}
const C = createContext<Ctx>(null as never);
export const useApp = () => useContext(C);

const saved = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const save = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage may be blocked */ } };

export function Provider({ children }: { children: ReactNode }) {
  const [countries, setCountries] = useState<Country[]>([]);
  const [rates, setRates] = useState<Record<string, number>>({});
  const [country, setCountryState] = useState(saved("sr_country") || "EG");
  const [store, setStoreState] = useState<Store>(saved("sr_store") === "epic" ? "epic" : "steam");
  const [status, setStatus] = useState<Status | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [watches, setWatches] = useState<Watch[]>([]);
  const [watchTarget, setWatchTarget] = useState<Ctx["watchTarget"]>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [query, setQuery] = useState("");
  const wasRefreshing = useRef(false);

  const setCountry = (c: string) => { setCountryState(c); save("sr_country", c); };
  const setStore = (s: Store) => { setStoreState(s); save("sr_store", s); };

  useEffect(() => {
    api<{ countries: Country[]; rates: Record<string, number> }>("/api/countries")
      .then((d) => { setCountries(d.countries); setRates(d.rates); })
      .catch((e) => setStatusError(e.message));
  }, []);

  const reloadWatches = useCallback(async () => {
    try { setWatches((await api<{ items: Watch[] }>("/api/watchlist")).items); } catch { /* shown on the watchlist page */ }
  }, []);
  useEffect(() => { reloadWatches(); const t = setInterval(reloadWatches, 60_000); return () => clearInterval(t); }, [reloadWatches]);

  const poll = useCallback(async () => {
    try {
      const s = await api<Status>(`/api/status?${qs({ country, store })}`);
      setStatus(s); setStatusError(null);
      if (wasRefreshing.current && !s.refreshing) { setVersion((v) => v + 1); reloadWatches(); }
      wasRefreshing.current = s.refreshing;
    } catch (e) { setStatusError((e as Error).message); }
  }, [country, store, reloadWatches]);

  useEffect(() => {
    wasRefreshing.current = false; setStatus(null); poll();
    const t = setInterval(poll, status?.refreshing ? 3000 : 30_000);
    return () => clearInterval(t);
  }, [poll, status?.refreshing]);

  const toast = useCallback((text: string, kind: "ok" | "error" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, text, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 6000 : 3000);
  }, []);

  const refresh = useCallback(async () => {
    try { await api("/api/refresh", { method: "POST", body: { country, store } }); await poll(); }
    catch (e) { toast((e as Error).message, "error"); }
  }, [country, store, poll, toast]);

  const value = useMemo<Ctx>(() => ({
    countries, rates, country, setCountry, store, setStore, status, statusError, refresh, refreshing: !!status?.refreshing, version,
    watches, reloadWatches, isWatched: (a, c = country) => watches.some((w) => w.appid === a && w.country === c),
    watchTarget, openWatch: (game, edit) => setWatchTarget({ game, edit }), closeWatch: () => setWatchTarget(null),
    toasts, toast, query, setQuery,
  }), [countries, rates, country, store, status, statusError, refresh, version, watches, reloadWatches, watchTarget, toasts, toast, query]);
  return <C.Provider value={value}>{children}</C.Provider>;
}
