import { useEffect, useState } from "react";
import { LuBookmarkCheck, LuBookmarkPlus, LuExternalLink, LuThumbsUp, LuUsers } from "react-icons/lu";
import { ago, compact, coverChain, freshness, money, storeName, storeUrl, when } from "../lib/format";
import { useApp } from "../lib/store";
import type { Game } from "../lib/types";
import { AddToLibrary, freeNow } from "./LibraryButtons";

export function StoreBadge({ store, className = "", always = false }: { store: "steam" | "epic"; className?: string; always?: boolean }) {
  if (store === "epic") return <span className={`rounded-md bg-black/75 px-1.5 py-0.5 text-[11px] font-semibold text-white ring-1 ring-white/25 ${className}`}>EPIC</span>;
  if (!always) return null;   // on Discover the Steam tab is already Steam, so only the library needs the mark
  return <span className={`rounded-md bg-[#1b2838]/90 px-1.5 py-0.5 text-[11px] font-semibold text-[#9cc0ff] ring-1 ring-[#66c0f4]/40 ${className}`}>STEAM</span>;
}

const hue = (name: string) => [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);

/** The game's picture. If one source fails the next is tried; if all fail, a coloured tile with its name stands in. */
export function Cover({ game, className = "", width = 640, priority = false }: { game: Pick<Game, "appid" | "name" | "image"> & { store?: "steam" | "epic" }; className?: string; width?: number; priority?: boolean }) {
  const chain = coverChain(game, width);
  const key = chain.join("|");
  const [i, setI] = useState(0);
  useEffect(() => setI(0), [key]);
  if (i >= chain.length) {
    const h = hue(game.name || "?");
    return (
      <div style={{ background: `linear-gradient(135deg, hsl(${h} 45% 22%), hsl(${(h + 50) % 360} 50% 12%))` }}
        className={`grid place-items-center p-3 text-center text-sm font-semibold leading-tight text-white/85 ${className}`}>
        <span className="line-clamp-3">{game.name}</span>
      </div>
    );
  }
  return <img key={chain[i]} src={chain[i]} alt="" loading={priority ? "eager" : "lazy"} decoding="async" {...(priority ? { fetchPriority: "high" as const } : {})}
    referrerPolicy="no-referrer" className={`object-cover bg-raised ${className}`} onError={() => setI(i + 1)} />;
}

export function Price({ game, big = false }: { game: Game; big?: boolean }) {
  if (game.final == null || !game.currency)
    return <span className="text-sm text-dim">Price unavailable</span>;
  const free = game.final === 0;
  const sale = (game.discount ?? 0) > 0;
  return (
    <div className="flex items-center gap-2 min-w-0">
      {sale && <span className="shrink-0 rounded-md bg-neon px-1.5 py-0.5 text-xs font-bold text-ink">-{game.discount}%</span>}
      <div className="min-w-0 leading-tight">
        {sale && <div className="text-xs text-dim line-through">{money(game.initial, game.currency)}</div>}
        <div className={`font-semibold ${big ? "text-2xl" : "text-base"} ${sale ? "text-neon" : ""}`}>{free ? "Free" : money(game.final, game.currency)}</div>
      </div>
    </div>
  );
}

export function FreeNote({ game }: { game: Game }) {
  if (!game.free_kind) return null;
  const now = game.free_kind === "now";
  return (
    <div className={`rounded-lg px-2.5 py-1.5 text-xs font-medium ${now ? "bg-neon/15 text-neon" : "bg-blue-soft text-[#9cc0ff]"}`}>
      {now ? `Free now · until ${when(game.free_end)}` : `Free from ${when(game.free_start)}`}
    </div>
  );
}

export function PriceMeta({ game }: { game: Game }) {
  const f = freshness(game.price_at);
  const dot = f === "fresh" ? "bg-neon" : f === "aging" ? "bg-warn" : "bg-bad";
  return (
    <div className="flex items-center justify-between gap-2 text-[11px] text-dim">
      <span className="truncate">
        {game.lowest != null && game.currency && game.final != null && game.lowest < game.final
          ? <>Lowest tracked {money(game.lowest, game.currency)}</> : game.lowest != null ? "Lowest tracked price" : "Tracking starts now"}
      </span>
      <span className="shrink-0 inline-flex items-center gap-1.5" title={f === "fresh" ? "Price checked recently" : "This price may be out of date"}>
        <span className={`size-1.5 rounded-full ${dot}`} />{ago(game.price_at)}
      </span>
    </div>
  );
}

export default function GameCard({ game, className = "" }: { game: Game; className?: string }) {
  const { openWatch, isWatched, country } = useApp();
  const watched = isWatched(game.appid);
  return (
    <article className={`group relative flex flex-col rounded-2xl bg-panel border border-edge overflow-hidden transition-colors hover:border-[#35466a] ${className}`}>
      <a href={`#/game/${game.appid}`} className="relative block" aria-label={`${game.name} details`}>
        <Cover game={game} className="w-full aspect-[460/215]" />
        <StoreBadge store={game.store} className="absolute left-2 top-2" />
      </a>
      <div className="flex flex-1 flex-col gap-2.5 p-3.5">
        <div className="min-h-[2.6rem]">
          <a href={`#/game/${game.appid}`} className="line-clamp-2 font-medium leading-snug hover:text-blue">{game.name}</a>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted min-h-4">
          {game.review_percent != null && game.review_count ? (
            <span className="inline-flex items-center gap-1"><LuThumbsUp size={12} className={game.review_percent >= 70 ? "text-neon" : game.review_percent >= 40 ? "text-warn" : "text-bad"} />{game.review_percent}% · {compact(game.review_count)}</span>
          ) : game.store === "epic" ? <span className="truncate text-dim">{game.developer ?? "Epic Games Store"}</span>
            : <span className="text-dim">No reviews yet</span>}
          {game.players ? <span className="inline-flex items-center gap-1"><LuUsers size={12} />{compact(game.players)} playing</span> : null}
        </div>
        <div className="mt-auto space-y-2">
          <FreeNote game={game} />
          <Price game={game} />
          <PriceMeta game={game} />
        </div>
        {freeNow(game) && <AddToLibrary game={game} className="w-full" />}
        <div className="flex gap-2 pt-0.5">
          <button onClick={() => openWatch(game)} className={`flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${watched ? "bg-blue-soft text-[#9cc0ff] hover:bg-[#213a6b]" : "bg-blue text-white hover:bg-[#4a8dff]"}`}>
            {watched ? <LuBookmarkCheck size={15} /> : <LuBookmarkPlus size={15} />}{watched ? "Watching" : "Add to Watchlist"}
          </button>
          <a href={storeUrl(game, country)} target="_blank" rel="noopener noreferrer" aria-label={`Open ${game.name} on ${storeName(game.store)}`} title={storeName(game.store)}
            className="grid place-items-center rounded-lg bg-raised px-3 text-muted hover:bg-edge hover:text-fg"><LuExternalLink size={15} /></a>
        </div>
      </div>
    </article>
  );
}


/** Larger card for Epic's weekly free games. */
export function FreeCard({ game }: { game: Game }) {
  const { country } = useApp();
  const now = game.free_kind === "now";
  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border border-edge bg-panel">
      <a href={`#/game/${game.appid}`} className="relative block" aria-label={`${game.name} details`}>
        <Cover game={game} className="w-full aspect-[460/215]" />
        <StoreBadge store="epic" className="absolute left-2 top-2" />
        <span className={`absolute right-2 top-2 rounded-md px-2 py-0.5 text-xs font-bold ${now ? "bg-neon text-ink" : "bg-blue text-white"}`}>{now ? "FREE NOW" : "COMING NEXT"}</span>
      </a>
      <div className="flex flex-1 flex-col gap-2 p-3.5">
        <a href={`#/game/${game.appid}`} className="line-clamp-2 font-medium leading-snug hover:text-blue">{game.name}</a>
        <p className="text-xs text-muted">{now ? `Claim until ${when(game.free_end)}` : `Free from ${when(game.free_start)} until ${when(game.free_end)}`}</p>
        <div className="mt-auto flex items-center justify-between gap-2 pt-1">
          <span className="text-sm text-dim">{game.initial ? <>Normally <span className="line-through">{money(game.initial, game.currency)}</span></> : ""}</span>
          <div className="flex shrink-0 items-center gap-2">
            {now && <AddToLibrary game={game} />}
            <a href={storeUrl(game, country)} target="_blank" rel="noopener noreferrer" aria-label={now ? "Open on Epic" : "View on Epic"} title={now ? "Open on Epic" : "View on Epic"}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-raised px-3 py-2 text-sm font-medium hover:bg-edge">
              <LuExternalLink size={14} />{now ? "" : "View on Epic"}
            </a>
          </div>
        </div>
      </div>
    </article>
  );
}
