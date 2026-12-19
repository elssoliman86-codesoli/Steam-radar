import { ReactNode, useEffect, useState } from "react";
import { LuBadgePercent, LuGift, LuSparkles, LuBookmarkCheck, LuBookmarkPlus, LuChevronRight, LuFlame, LuHistory, LuStar, LuThumbsUp, LuTrendingUp, LuTrophy, LuUsers } from "react-icons/lu";
import GameGrid from "../components/GameGrid";
import GameCard, { Cover, FreeCard, Price } from "../components/GameCard";
import { CardSkeleton, Empty, ErrorBox } from "../components/ui";
import { compact } from "../lib/format";
import { useApp } from "../lib/store";
import { usePaged } from "../lib/usePaged";
import type { Game } from "../lib/types";
import { Controls, SECTIONS, useControls } from "./Section";

const ICONS: Record<string, ReactNode> = {
  popular: <LuUsers size={18} />, top_rated: <LuStar size={18} />, trending: <LuTrendingUp size={18} />,
  deals: <LuBadgePercent size={18} />, recent: <LuHistory size={18} />,
  epic_popular: <LuUsers size={18} />, epic_deals: <LuBadgePercent size={18} />, epic_new: <LuSparkles size={18} />,
};

function Rail({ id }: { id: string }) {
  const s = usePaged({ section: id });
  const meta = SECTIONS[id];
  if (!s.loading && !s.error && !s.items.length) return null;   // e.g. no discounts right now
  return (
    <section aria-label={meta.title}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-2.5 text-lg font-semibold tracking-tight"><span className="text-blue">{ICONS[id]}</span>{meta.title}</h2>
        <a href={`#/section/${id}`} className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-sm text-muted hover:bg-panel hover:text-fg">View All<LuChevronRight size={15} /></a>
      </div>
      {s.error && !s.items.length ? <ErrorBox message={s.error} onRetry={s.reload} /> : (
        <div className="rail -mx-4 flex gap-4 overflow-x-auto px-4 pb-2 lg:mx-0 lg:px-0">
          {s.items.slice(0, 12).map((g) => <GameCard key={g.appid} game={g} className="w-[268px] shrink-0" />)}
          {s.loading && Array.from({ length: 6 }, (_, i) => <div key={i} className="w-[268px] shrink-0"><CardSkeleton /></div>)}
        </div>
      )}
    </section>
  );
}

const MODES = [["overall", "Overall", LuTrophy], ["popular", "Most popular", LuUsers], ["rated", "Highest rated", LuStar], ["played", "Most played now", LuFlame], ["deals", "Best deals", LuBadgePercent]] as const;

function RankedRow({ game, rank }: { game: Game; rank: number }) {
  const { openWatch, isWatched } = useApp();
  const watched = isWatched(game.appid);
  return (
    <li className="flex min-w-0 items-center gap-3 sm:gap-4 rounded-2xl border border-edge bg-panel p-2.5 pr-3.5 hover:border-[#35466a] transition-colors">
      <span className={`rank w-9 sm:w-16 shrink-0 text-center text-3xl sm:text-5xl ${rank <= 3 ? "rank-top" : ""}`} aria-label={`Rank ${rank}`}>{rank}</span>
      <a href={`#/game/${game.appid}`} className="shrink-0"><Cover game={game} className="w-[88px] sm:w-32 rounded-lg aspect-[460/215]" /></a>
      <div className="min-w-0 flex-1 space-y-1">
        <a href={`#/game/${game.appid}`} className="block truncate font-medium hover:text-blue">{game.name}</a>
        <div className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
          {game.review_percent != null && <span className="inline-flex items-center gap-1"><LuThumbsUp size={11} className="text-neon" />{game.review_percent}% · {compact(game.review_count)}</span>}
          {game.players ? <span>{compact(game.players)} playing</span> : null}
        </div>
        <Price game={game} />
      </div>
      <button onClick={() => openWatch(game)} aria-label={watched ? `Watching ${game.name}` : `Add ${game.name} to Watchlist`} title={watched ? "Watching" : "Add to Watchlist"}
        className={`grid size-10 shrink-0 place-items-center rounded-xl ${watched ? "bg-blue-soft text-[#9cc0ff]" : "bg-blue text-white hover:bg-[#4a8dff]"}`}>
        {watched ? <LuBookmarkCheck size={18} /> : <LuBookmarkPlus size={18} />}
      </button>
    </li>
  );
}

function Top50() {
  const [mode, setMode] = useState<string>("overall");
  const [open, setOpen] = useState(false);
  const s = usePaged({ section: "top50", mode });
  const shown = open ? s.items : s.items.slice(0, 10);
  useEffect(() => { if (open && s.hasMore && !s.loading) s.more(); });
  return (
    <section aria-labelledby="top50">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 id="top50" className="text-xl font-bold tracking-wide">TOP 50 STEAM GAMES</h2>
          <p className="mt-1 text-sm text-muted">Rebuilt from live Steam data: players online, review score and review volume.</p>
        </div>
        <div className="rail flex gap-1.5 overflow-x-auto rounded-xl bg-panel p-1 max-w-full" role="tablist">
          {MODES.map(([v, label, Icon]) => (
            <button key={v} role="tab" aria-selected={mode === v} onClick={() => { setMode(v); setOpen(false); }}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm ${mode === v ? "bg-blue text-white" : "text-muted hover:text-fg"}`}><Icon size={14} />{label}</button>
          ))}
        </div>
      </div>
      {s.error && !s.items.length ? <ErrorBox message={s.error} onRetry={s.reload} /> :
        !s.loading && !s.items.length ? <Empty title="Top 50 isn't ready yet">It appears as soon as Steam's popular and top rated lists have loaded.</Empty> : (
          <>
            <ol className="grid grid-cols-[minmax(0,1fr)] gap-2.5 xl:grid-cols-2">
              {shown.map((g, i) => <RankedRow key={g.appid} game={g} rank={i + 1} />)}
              {s.loading && Array.from({ length: 4 }, (_, i) => <li key={i} className="skeleton h-[88px] rounded-2xl" />)}
            </ol>
            {s.items.length > 10 && (
              <div className="mt-4 text-center">
                <button onClick={() => setOpen(!open)} className="rounded-xl bg-raised px-5 py-2.5 text-sm font-medium hover:bg-edge">{open ? "Show top 10 only" : `Show all ${Math.min(50, s.total)}`}</button>
              </div>
            )}
          </>
        )}
    </section>
  );
}

function Search({ q }: { q: string }) {
  const c = useControls();
  const { store } = useApp();
  const s = usePaged({ section: store === "epic" ? "epic_popular" : "popular", q, ...c.params });
  return (
    <div className="space-y-5">
      <h2 className="text-xl font-semibold tracking-tight">Results for "{q}"</h2>
      <Controls {...c} epic={store === "epic"} />
      <GameGrid s={s} searching />
    </div>
  );
}

function StoreTabs() {
  const { store, setStore } = useApp();
  return (
    <div role="tablist" aria-label="Store" className="inline-flex rounded-xl bg-panel p-1">
      {([["steam", "Steam"], ["epic", "Epic Games"]] as const).map(([v, label]) => (
        <button key={v} role="tab" aria-selected={store === v} onClick={() => setStore(v)}
          className={`rounded-lg px-4 py-1.5 text-sm font-medium ${store === v ? "bg-blue text-white" : "text-muted hover:text-fg"}`}>{label}</button>
      ))}
    </div>
  );
}

function FreeGames({ steam = false }: { steam?: boolean }) {
  const s = usePaged({ section: steam ? "steam_free" : "epic_free" });
  return (
    <section aria-labelledby="free">
      <div className="mb-3 flex items-end justify-between">
        <div>
          <h2 id="free" className="flex items-center gap-2.5 text-xl font-bold tracking-tight"><span className="text-neon"><LuGift size={20} /></span>{steam ? "Free to Keep" : "Free Games"}</h2>
          <p className="mt-1 text-sm text-muted">{steam ? "Paid games that are 100% off right now. Add them to your library before the sale ends." : "Epic's weekly free games. Claim them before they end."}</p>
        </div>
        <a href={`#/section/${steam ? "steam_free" : "epic_free"}`} className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-sm text-muted hover:bg-panel hover:text-fg">View All<LuChevronRight size={15} /></a>
      </div>
      {s.error && !s.items.length ? <ErrorBox message={s.error} onRetry={s.reload} /> :
        !s.loading && !s.items.length ? <Empty icon={<LuGift size={22} />} title={steam ? "No paid games are 100% off on Steam right now" : "No free games listed right now"}>{steam ? "This list updates by itself, and Steam Radar can add new ones to your account for you." : "Epic usually swaps its free games every Thursday. This updates by itself."}</Empty> : (
          <div className="grid grid-cols-1 gap-4 min-[520px]:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {s.items.map((g) => steam ? <GameCard key={g.appid} game={g} /> : <FreeCard key={g.appid} game={g} />)}
            {s.loading && Array.from({ length: 3 }, (_, i) => <CardSkeleton key={i} />)}
          </div>
        )}
    </section>
  );
}

export default function Discover({ query }: { query: string }) {
  const { store } = useApp();
  return (
    <div className="space-y-8">
      <StoreTabs />
      {query.trim().length >= 2 ? <Search q={query.trim()} /> : store === "epic" ? (
        <div className="space-y-10">
          <FreeGames />
          {["epic_popular", "epic_deals", "epic_new"].map((id) => <Rail key={id} id={id} />)}
        </div>
      ) : (
        <div className="space-y-10">
          <FreeGames steam />
          <Top50 />
          {["popular", "top_rated", "trending", "deals", "recent"].map((id) => <Rail key={id} id={id} />)}
        </div>
      )}
    </div>
  );
}
