import { useEffect, useState } from "react";
import { LuArrowLeft, LuBookmarkCheck, LuBookmarkPlus, LuExternalLink, LuThumbsUp, LuUsers } from "react-icons/lu";
import Chart from "../components/Chart";
import { Cover, FreeNote, Price, PriceMeta, StoreBadge } from "../components/GameCard";
import { AddToLibrary, AutoAdd, freeNow } from "../components/LibraryButtons";
import { ErrorBox, Skeleton, btnGhost, btnPrimary } from "../components/ui";
import { api, qs } from "../lib/api";
import { compact, dateTime, historyName, historyUrl, money, storeName, storeUrl } from "../lib/format";
import { useApp } from "../lib/store";
import type { GameDetail } from "../lib/types";

export default function GamePage({ id }: { id: string }) {
  const { country, openWatch, isWatched, watches, version } = useApp();
  const [d, setD] = useState<GameDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [n, setN] = useState(0);
  const [added, setAdded] = useState(false);
  useEffect(() => setAdded(false), [id]);
  useEffect(() => {
    const ac = new AbortController();
    setD(null); setError(null);
    api<GameDetail>(`/api/games/${id}?${qs({ country })}`, { signal: ac.signal }).then(setD).catch((e) => e.name !== "AbortError" && setError(e.message));
    return () => ac.abort();
  }, [id, country, n, version]);

  const back = <a href="#/" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg mb-4"><LuArrowLeft size={15} />Discover</a>;
  if (error) return <div>{back}<ErrorBox message={error} onRetry={() => setN(n + 1)} /></div>;
  if (!d) return <div>{back}<Skeleton className="h-64 w-full" /><Skeleton className="mt-4 h-40 w-full" /></div>;

  const { game, details, history } = d;
  const watched = isWatched(game.appid);
  const watch = watches.find((w) => w.appid === game.appid && w.country === country);
  const lowest = game.lowest != null && game.currency ? money(game.lowest, game.currency) : null;
  return (
    <div className="max-w-5xl">
      {back}
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <div className="relative"><Cover game={game} width={960} priority className="w-full rounded-2xl aspect-[460/215] max-h-[340px]" /><StoreBadge store={game.store} className="absolute left-3 top-3" /></div>
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">{game.name}</h2>
            <p className="mt-1.5 text-sm text-muted">
              {[details?.developers?.join(", "), details?.genres?.slice(0, 3).join(", "), details?.release_date || game.release_date].filter(Boolean).join(" · ")}
            </p>
            {details?.description ? <p className="mt-4 max-w-prose leading-relaxed text-[#cfd8e6]">{details.description}</p>
              : <p className="mt-4 text-sm text-dim">{d.error ? `Steam's description couldn't be loaded: ${d.error}` : "Steam has no description for this game."}</p>}
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {game.store === "epic" ? (
              <Stat label="Player reviews" value="Not provided by Epic" sub="Epic doesn't publish ratings or player counts" />
            ) : (<>
              <Stat icon={<LuThumbsUp size={15} />} label="Player reviews" value={game.review_percent != null ? `${game.review_percent}% positive` : "Not available"} sub={game.review_count ? `${compact(game.review_count)} reviews` : undefined} />
              <Stat icon={<LuUsers size={15} />} label="Playing now" value={game.players ? game.players.toLocaleString() : "Not in top charts"} />
            </>)}
            {details?.metacritic != null && <Stat label="Metacritic" value={String(details.metacritic)} />}
          </div>
          <section className="rounded-2xl border border-edge bg-panel p-5">
            <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-semibold">Price history</h3>
              <a href={historyUrl(game)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-sm text-blue hover:underline">Full history on {historyName(game.store)}<LuExternalLink size={13} /></a>
            </div>
            {history.length >= 2 ? <Chart points={history} /> : (
              <p className="py-6 text-sm text-muted">{history.length === 1 ? "Steam Radar has recorded one price so far. The chart appears after the price changes." : "No prices recorded yet."} Steam Radar only records changes it sees, so for years of history, open {historyName(game.store)}.</p>
            )}
            {history.length > 0 && <p className="mt-3 text-xs text-dim">Tracked since {dateTime(history[0].recorded_at)}.{lowest ? ` Lowest tracked: ${lowest}.` : ""}</p>}
          </section>
        </div>
        <aside className="space-y-4 lg:sticky lg:top-24 self-start">
          <div className="rounded-2xl border border-edge bg-panel p-5 space-y-4">
            <FreeNote game={game} />
            <Price game={game} big />
            <PriceMeta game={game} />
            <div className="space-y-2">
              {freeNow(game) && <AddToLibrary game={game} className="w-full !py-2.5" onAdded={() => setAdded(true)} />}
              <button className={`${btnPrimary} w-full`} onClick={() => openWatch(game, watch)}>
                {watched ? <LuBookmarkCheck size={16} /> : <LuBookmarkPlus size={16} />}{watched ? "Edit price alert" : "Add to Watchlist"}
              </button>
              <a className={`${btnGhost} w-full`} href={storeUrl(game, country)} target="_blank" rel="noopener noreferrer"><LuExternalLink size={15} />{storeName(game.store)}</a>
            </div>
            <AutoAdd game={{ ...game, owned: game.owned || added }} />
            {watch && <p className="text-xs text-muted">{watch.mode === "any_drop" ? "Watching for any price drop." : `Alert at ${watch.target} ${watch.target_currency} or lower.`}</p>}
          </div>
        </aside>
      </div>
    </div>
  );
}

function Stat({ icon, label, value, sub }: { icon?: React.ReactNode; label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-edge bg-panel p-3.5">
      <div className="flex items-center gap-1.5 text-xs text-muted">{icon}{label}</div>
      <div className="mt-1 font-semibold">{value}</div>{sub && <div className="text-xs text-dim">{sub}</div>}
    </div>
  );
}
