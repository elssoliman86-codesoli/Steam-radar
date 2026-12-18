import { useState } from "react";
import { LuBookmarkCheck, LuBookmarkPlus, LuExternalLink, LuThumbsUp, LuUsers } from "react-icons/lu";
import { ago, compact, cover, freshness, money, steamUrl } from "../lib/format";
import { useApp } from "../lib/store";
import type { Game } from "../lib/types";

export function Cover({ game, className = "" }: { game: Pick<Game, "appid" | "name" | "image">; className?: string }) {
  const [src, setSrc] = useState(cover(game.appid));
  const [dead, setDead] = useState(false);
  if (dead) return <div className={`grid place-items-center bg-raised text-dim text-xs p-2 text-center ${className}`}>{game.name}</div>;
  return <img src={src} alt="" loading="lazy" decoding="async" className={`object-cover bg-raised ${className}`}
    onError={() => { if (game.image && src !== game.image) setSrc(game.image); else setDead(true); }} />;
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
      <a href={`#/game/${game.appid}`} className="block" aria-label={`${game.name} details`}>
        <Cover game={game} className="w-full aspect-[460/215]" />
      </a>
      <div className="flex flex-1 flex-col gap-2.5 p-3.5">
        <div className="min-h-[2.6rem]">
          <a href={`#/game/${game.appid}`} className="line-clamp-2 font-medium leading-snug hover:text-blue">{game.name}</a>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted min-h-4">
          {game.review_percent != null && game.review_count ? (
            <span className="inline-flex items-center gap-1"><LuThumbsUp size={12} className={game.review_percent >= 70 ? "text-neon" : game.review_percent >= 40 ? "text-warn" : "text-bad"} />{game.review_percent}% · {compact(game.review_count)}</span>
          ) : <span className="text-dim">No reviews yet</span>}
          {game.players ? <span className="inline-flex items-center gap-1"><LuUsers size={12} />{compact(game.players)} playing</span> : null}
        </div>
        <div className="mt-auto space-y-2">
          <Price game={game} />
          <PriceMeta game={game} />
        </div>
        <div className="flex gap-2 pt-0.5">
          <button onClick={() => openWatch(game)} className={`flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${watched ? "bg-blue-soft text-[#9cc0ff] hover:bg-[#213a6b]" : "bg-blue text-white hover:bg-[#4a8dff]"}`}>
            {watched ? <LuBookmarkCheck size={15} /> : <LuBookmarkPlus size={15} />}{watched ? "Watching" : "Add to Watchlist"}
          </button>
          <a href={steamUrl(game.appid, country)} target="_blank" rel="noopener noreferrer" aria-label={`Open ${game.name} on Steam Store`} title="Steam Store"
            className="grid place-items-center rounded-lg bg-raised px-3 text-muted hover:bg-edge hover:text-fg"><LuExternalLink size={15} /></a>
        </div>
      </div>
    </article>
  );
}

