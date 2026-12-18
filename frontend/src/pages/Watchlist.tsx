import { useState } from "react";
import { LuBookmarkPlus, LuCircleAlert, LuExternalLink, LuPencil, LuTrash2 } from "react-icons/lu";
import { Cover, StoreBadge } from "../components/GameCard";
import { Empty, btnGhost } from "../components/ui";
import { api } from "../lib/api";
import { ago, amount, money, storeName, storeUrl } from "../lib/format";
import { useApp } from "../lib/store";
import type { Watch, WatchState } from "../lib/types";

const TABS: [string, string][] = [["all", "All"], ["reached", "Target Reached"], ["dropped", "Price Dropped"], ["waiting", "Waiting for Target"]];
const CHIP: Record<WatchState, [string, string]> = {
  reached: ["Target reached", "bg-neon text-ink"], dropped: ["Price dropped", "bg-blue-soft text-[#9cc0ff]"],
  waiting: ["Waiting", "bg-raised text-muted"], unavailable: ["No price", "bg-[#2a1519] text-[#ffb3b3]"],
};

function Row({ w }: { w: Watch }) {
  const { openWatch, reloadWatches, toast } = useApp();
  const [confirm, setConfirm] = useState(false);
  const game = { appid: w.appid, name: w.name, image: w.image, store: w.store, slug: w.slug };
  const cur = w.price_currency;
  const tc = w.target_currency;
  const diff = w.difference;
  async function remove() {
    try { await api(`/api/watchlist/${w.id}`, { method: "DELETE" }); await reloadWatches(); toast("Removed from Watchlist"); }
    catch (e) { toast((e as Error).message, "error"); }
  }
  const [label, cls] = CHIP[w.state];
  return (
    <li className="rounded-2xl border border-edge bg-panel p-3.5 sm:p-4">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
        <a href={`#/game/${w.appid}`} className="flex items-center gap-3.5 sm:w-[340px] shrink-0 min-w-0">
          <div className="relative shrink-0"><Cover game={game} className="w-28 sm:w-32 rounded-lg aspect-[460/215]" /><StoreBadge store={w.store} className="absolute left-1.5 top-1.5" /></div>
          <div className="min-w-0">
            <p className="truncate font-medium hover:text-blue">{w.name}</p>
            <p className="text-xs text-muted">{w.country_name}</p>
            <span className={`mt-1.5 inline-block rounded-md px-2 py-0.5 text-xs font-semibold ${cls}`}>{label}</span>
          </div>
        </a>
        <dl className="grid flex-1 grid-cols-3 gap-3 text-sm">
          <div><dt className="text-xs text-dim">Current</dt><dd className="font-semibold">{w.final != null ? money(w.final, cur) : "Unavailable"}
            {w.final != null && tc && cur !== tc && w.current != null && <span className="block text-xs font-normal text-muted">≈ {amount(w.current, tc)}</span>}</dd></div>
          <div><dt className="text-xs text-dim">Target</dt><dd className="font-semibold">{w.mode === "target" && w.target != null && tc ? amount(w.target, tc) : "Any drop"}</dd></div>
          <div><dt className="text-xs text-dim">Difference</dt>
            <dd className={`font-semibold ${diff != null && diff <= 0 ? "text-neon" : ""}`}>{diff == null || !tc ? "—" : diff <= 0 ? `${amount(Math.abs(diff), tc)} under` : `${amount(diff, tc)} over`}</dd></div>
        </dl>
        <div className="flex items-center gap-2 sm:flex-col sm:items-end sm:w-36">
          <span className="mr-auto sm:mr-0 text-xs text-dim">Checked {ago(w.checked_at)}</span>
          {confirm ? (
            <div className="flex gap-1.5"><button onClick={remove} className="rounded-lg bg-bad px-3 py-1.5 text-sm font-medium text-ink">Remove</button><button onClick={() => setConfirm(false)} className={`${btnGhost} !px-3 !py-1.5`}>Keep</button></div>
          ) : (
            <div className="flex gap-1.5">
              <button onClick={() => openWatch(game, w)} aria-label={`Edit target for ${w.name}`} title="Edit target" className="grid size-9 place-items-center rounded-lg bg-raised text-muted hover:bg-edge hover:text-fg"><LuPencil size={15} /></button>
              <a href={storeUrl(w, w.country)} target="_blank" rel="noopener noreferrer" aria-label={storeName(w.store)} title={storeName(w.store)} className="grid size-9 place-items-center rounded-lg bg-raised text-muted hover:bg-edge hover:text-fg"><LuExternalLink size={15} /></a>
              <button onClick={() => setConfirm(true)} aria-label={`Remove ${w.name}`} title="Remove" className="grid size-9 place-items-center rounded-lg bg-raised text-muted hover:bg-[#3a1c22] hover:text-bad"><LuTrash2 size={15} /></button>
            </div>
          )}
        </div>
      </div>
      {w.error && <p className="mt-3 flex items-center gap-2 rounded-lg bg-[#2b2210] px-3 py-2 text-xs text-warn"><LuCircleAlert size={14} className="shrink-0" />Last check failed: {w.error}. We'll retry automatically.</p>}
    </li>
  );
}

export default function Watchlist() {
  const { watches } = useApp();
  const [tab, setTab] = useState("all");
  const counts: Record<string, number> = { all: watches.length };
  for (const w of watches) counts[w.state] = (counts[w.state] ?? 0) + 1;
  const shown = tab === "all" ? watches : watches.filter((w) => w.state === tab);
  return (
    <div className="space-y-5 max-w-5xl">
      <div className="rail flex gap-1.5 overflow-x-auto" role="tablist">
        {TABS.map(([v, l]) => (
          <button key={v} role="tab" aria-selected={tab === v} onClick={() => setTab(v)}
            className={`shrink-0 rounded-xl px-4 py-2 text-sm font-medium ${tab === v ? "bg-blue text-white" : "bg-panel text-muted hover:text-fg"}`}>{l}<span className="ml-2 opacity-70">{counts[v] ?? 0}</span></button>
        ))}
      </div>
      {!watches.length ? (
        <Empty icon={<LuBookmarkPlus size={22} />} title="Nothing on your Watchlist yet">Open any game in Discover and choose Add to Watchlist. Pick a country and a target price, and Steam Radar alerts you when it's reached.</Empty>
      ) : !shown.length ? <Empty title="No games in this filter">Games appear here when their price status matches.</Empty> : (
        <ul className="space-y-3">{shown.map((w) => <Row key={w.id} w={w} />)}</ul>
      )}
    </div>
  );
}
