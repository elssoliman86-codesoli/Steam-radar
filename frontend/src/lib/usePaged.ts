import { useCallback, useEffect, useRef, useState } from "react";
import { api, qs } from "./api";
import { useApp } from "./store";
import type { Game, GamePage } from "./types";

export type Params = Record<string, string | number | boolean | undefined>;

export function usePaged(params: Params, enabled = true) {
  const { country, store, version } = useApp();
  const [items, setItems] = useState<Game[]>([]);
  const [total, setTotal] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const page = useRef(0);
  const ac = useRef<AbortController | null>(null);
  const key = JSON.stringify(params);

  const load = useCallback(async (p: number) => {
    ac.current?.abort();
    const c = (ac.current = new AbortController());
    setLoading(true);
    try {
      const d = await api<GamePage>(`/api/games?${qs({ store, ...JSON.parse(key), country, page: p })}`, { signal: c.signal });
      page.current = p;
      setItems((prev) => (p === 0 ? d.items : [...prev, ...d.items.filter((g) => !prev.some((x) => x.appid === g.appid))]));
      setTotal(d.total); setHasMore(d.has_more); setError(null);
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
      else return;
    }
    setLoading(false);
  }, [key, country, store]);

  useEffect(() => { if (enabled) { setItems([]); load(0); } return () => ac.current?.abort(); }, [load, version, enabled]);
  return { items, total, hasMore, loading, error, reload: () => load(0), more: () => !loading && hasMore && load(page.current + 1) };
}
