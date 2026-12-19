import { useCallback, useEffect, useRef, useState } from "react";
import { LuCircleCheck, LuGift, LuLibrary, LuTriangleAlert } from "react-icons/lu";
import { Cover, StoreBadge } from "../components/GameCard";
import { CardSkeleton, Empty, ErrorBox, btnGhost, btnPrimary, field } from "../components/ui";
import { api, qs } from "../lib/api";
import { bridge } from "../lib/bridge";
import { ago, when } from "../lib/format";
import { useApp } from "../lib/store";
import type { Claim, LibraryItem, LibraryResponse, Store } from "../lib/types";

const TABS: [string, string][] = [["", "All"], ["steam", "Steam"], ["epic", "Epic Games"]];

export default function Library() {
  const { toast } = useApp();
  const [store, setStore] = useState("");
  const [draft, setDraft] = useState(""); const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<LibraryResponse | null>(null);
  const [items, setItems] = useState<LibraryItem[]>([]);
  const [error, setError] = useState("");
  const [claiming, setClaiming] = useState(false);
  const meta = useRef<LibraryResponse | null>(null);

  useEffect(() => { const t = setTimeout(() => setQ(draft.trim()), 300); return () => clearTimeout(t); }, [draft]);
  useEffect(() => { setPage(1); }, [store, q]);

  const load = useCallback(async (p = page) => {
    try {
      const d = await api<LibraryResponse>(`/api/library?${qs({ store, q, page: p })}`);
      if (p === 1) meta.current = d;
      setData({ ...(meta.current ?? d), items: d.items, total: d.total, pages: d.pages, counts: d.counts });
      setItems((prev) => (p === 1 ? d.items : [...prev, ...d.items]));
      setError("");
    } catch (e) { setError((e as Error).message); }
  }, [store, q, page]);
  useEffect(() => { load(page); }, [load, page]);
  useEffect(() => { const on = () => { if (!document.hidden) { setPage(1); load(1); } }; document.addEventListener("visibilitychange", on); return () => document.removeEventListener("visibilitychange", on); }, [load]);

  const accounts = data?.accounts ?? [];
  const reading = accounts.some((a) => a.connected && a.status === "ok" && !a.synced_at);
  const pending = data?.pending ?? [];
  // keep the page current while the app is claiming or a library is still being read
  useEffect(() => {
    if (!claiming && !reading) return;
    const t = setInterval(() => { setPage(1); load(1); }, 3000);
    const stop = setTimeout(() => setClaiming(false), 4 * 60 * 1000);
    return () => { clearInterval(t); clearTimeout(stop); };
  }, [claiming, reading, load]);
  useEffect(() => { if (claiming && data && !pending.length) { setClaiming(false); toast("Free games claimed"); } }, [claiming, data, pending.length, toast]);

  if (error && !data) return <ErrorBox message={error} onRetry={() => load(1)} />;
  if (!data) return <div className="grid grid-cols-2 gap-4 lg:grid-cols-4 xl:grid-cols-5">{Array.from({ length: 10 }, (_, i) => <CardSkeleton key={i} />)}</div>;

  const connected = accounts.filter((a) => a.connected);
  const expired = connected.filter((a) => a.status === "expired");
  const total = (data.counts.steam ?? 0) + (data.counts.epic ?? 0);
  const claimNow = () => {
    const b = bridge();
    if (!b?.claimEpic) { toast("Claiming on Epic works in the Android app.", "error"); return; }
    setClaiming(true); b.claimEpic();
  };

  if (!connected.length && !expired.length) return (
    <Empty icon={<LuLibrary size={22} />} title="Connect your accounts to build your library">
      <p>Sign in to Steam and Epic Games in Settings. Every game on both accounts shows up here, and free games get added for you.</p>
      <a href="#/settings" className={`${btnPrimary} mt-4`}>Open Settings</a>
    </Empty>
  );

  return (
    <div className="space-y-6">
      {expired.map((a) => (
        <div key={a.store} className="flex flex-wrap items-center gap-3 rounded-2xl border border-warn/40 bg-[#2b2210] px-4 py-3 text-sm text-warn">
          <LuTriangleAlert size={16} className="shrink-0" />
          <span className="min-w-0 flex-1">Your {a.store === "steam" ? "Steam" : "Epic Games"} sign-in expired, so this list may be out of date.</span>
          <a href="#/settings" className="font-semibold underline">Sign in again</a>
        </div>
      ))}

      {pending.length > 0 && (
        <section className="rounded-2xl border border-neon/30 bg-panel p-4 sm:p-5">
          <div className="flex flex-wrap items-center gap-3">
            <LuGift className="text-neon" size={20} />
            <div className="min-w-0 flex-1">
              <h2 className="font-semibold">{pending.length === 1 ? "1 free Epic game is waiting" : `${pending.length} free Epic games are waiting`}</h2>
              <p className="text-sm text-muted">Epic only lets a signed-in browser claim, so Steam Radar opens its page and clicks through for you. If Epic shows a captcha, solve it and the app carries on.</p>
            </div>
            <button className={btnPrimary} disabled={claiming} onClick={claimNow}>{claiming ? "Claiming…" : "Claim now"}</button>
          </div>
          <ul className="mt-3 divide-y divide-edge text-sm">
            {pending.map((p) => <li key={p.id} className="flex justify-between gap-3 py-2"><a href={`#/game/${p.appid}`} className="truncate hover:text-blue">{p.title}</a><span className="shrink-0 text-xs text-dim">until {when(p.window_end)}</span></li>)}
          </ul>
        </section>
      )}

      {(data.claims ?? []).filter((c) => c.status !== "needs_user").length > 0 && <Claims claims={(data.claims ?? []).filter((c) => c.status !== "needs_user")} />}

      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" className="flex gap-1 rounded-xl bg-panel p-1">
          {TABS.map(([v, label]) => {
            const n = v ? data.counts[v as Store] ?? 0 : total;
            return <button key={v} role="tab" aria-selected={store === v} onClick={() => setStore(v)}
              className={`rounded-lg px-3.5 py-1.5 text-sm font-medium ${store === v ? "bg-blue text-white" : "text-muted hover:text-fg"}`}>{label}<span className="ml-1.5 text-xs opacity-70">{n}</span></button>;
          })}
        </div>
        <input className={`${field} sm:max-w-xs`} placeholder="Search your library" aria-label="Search your library" value={draft} onChange={(e) => setDraft(e.target.value)} />
        {reading && <span className="text-xs text-muted">Reading your library…</span>}
      </div>

      {items.length === 0 ? (
        <Empty icon={<LuLibrary size={22} />} title={q ? "No games match your search" : reading ? "Reading your library" : "Nothing here yet"}>
          {q ? "Try a different name." : reading ? "Large libraries take a minute the first time." : "Games from your signed-in accounts will appear here."}
        </Empty>
      ) : (
        <>
          <ul className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4 xl:grid-cols-5">{items.map((it) => <Item key={it.store + it.item_id} it={it} />)}</ul>
          {data.pages > page && <div className="flex justify-center"><button className={btnGhost} onClick={() => setPage(page + 1)}>Show more</button></div>}
        </>
      )}
    </div>
  );
}

function Item({ it }: { it: LibraryItem }) {
  const inner = (
    <>
      <div className="relative">
        <Cover game={{ appid: it.appid ?? 0, name: it.name, image: it.image, store: it.store }} className="aspect-[460/215] w-full" />
        <StoreBadge store={it.store} always className="absolute left-2 top-2" />
      </div>
      <div className="p-3">
        <p className="line-clamp-2 text-sm font-medium leading-snug">{it.name}</p>
        {it.source === "claimed" && <p className="mt-1.5 inline-flex items-center gap-1 rounded-md bg-neon/15 px-1.5 py-0.5 text-[11px] font-medium text-neon"><LuCircleCheck size={11} />Claimed by Steam Radar</p>}
      </div>
    </>
  );
  const cls = "block overflow-hidden rounded-2xl border border-edge bg-panel transition-colors";
  return <li>{it.appid ? <a href={`#/game/${it.appid}`} className={`${cls} hover:border-[#35466a]`}>{inner}</a> : <div className={cls}>{inner}</div>}</li>;
}

function Claims({ claims }: { claims: Claim[] }) {
  return (
    <section>
      <h2 className="mb-2 text-sm font-semibold text-muted">Recent free-game claims</h2>
      <ul className="divide-y divide-edge rounded-2xl border border-edge bg-panel text-sm">
        {claims.slice(0, 6).map((c) => (
          <li key={c.id} className="flex items-center gap-3 px-4 py-2.5">
            <StoreBadge store={c.store} always />
            <span className="min-w-0 flex-1 truncate">{c.title}{c.status === "failed" && c.message && <span className="block truncate text-xs text-dim">{c.message}</span>}</span>
            <span className={`shrink-0 rounded-md px-2 py-0.5 text-xs font-semibold ${c.status === "claimed" ? "bg-neon/15 text-neon" : "bg-[#2a1519] text-[#ffb3b3]"}`}>{c.status === "claimed" ? "Claimed" : "Could not claim"}</span>
            <span className="hidden shrink-0 text-xs text-dim sm:block">{ago(c.updated_at)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
