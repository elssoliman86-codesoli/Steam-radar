import { useEffect, useRef } from "react";
import { LuGamepad2 } from "react-icons/lu";
import { useApp } from "../lib/store";
import type { Game } from "../lib/types";
import GameCard from "./GameCard";
import { CardSkeleton, Empty, ErrorBox } from "./ui";

export const gridCls = "grid grid-cols-1 min-[520px]:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4";

export function EmptyData({ searching }: { searching?: boolean }) {
  const { status } = useApp();
  if (searching) return <Empty icon={<LuGamepad2 size={22} />} title="No games found">Try another name, or check the spelling.</Empty>;
  if (status?.refreshing) return <Empty title="Loading games from Steam">The first load takes about a minute. This page fills in by itself.</Empty>;
  return <Empty title="No games to show yet">{status?.error ? `Steam data couldn't be loaded: ${status.error}` : "Press refresh to load games from Steam."}</Empty>;
}

export default function GameGrid({ s, searching }: { s: { items: Game[]; loading: boolean; error: string | null; hasMore: boolean; more: () => void; reload: () => void }; searching?: boolean }) {
  const end = useRef<HTMLDivElement>(null);
  const { status } = useApp();
  useEffect(() => {
    if (!end.current || !s.hasMore) return;
    const io = new IntersectionObserver((e) => e[0].isIntersecting && s.more(), { rootMargin: "600px" });
    io.observe(end.current);
    return () => io.disconnect();
  });
  if (s.error && !s.items.length) return <ErrorBox message={s.error} onRetry={s.reload} />;
  if (!s.items.length && !s.loading) return <EmptyData searching={searching} />;
  return (
    <>
      <div className={gridCls}>
        {s.items.map((g) => <GameCard key={g.appid} game={g} />)}
        {s.loading && Array.from({ length: s.items.length ? 4 : 8 }, (_, i) => <CardSkeleton key={`sk${i}`} />)}
      </div>
      {s.loading && !s.items.length && status?.refreshing && <p className="mt-6 text-center text-sm text-muted">Loading games from Steam for the first time. This can take about a minute.</p>}
      {s.error && s.items.length > 0 && <div className="mt-4"><ErrorBox message={s.error} onRetry={s.more} /></div>}
      <div ref={end} className="h-8" />
    </>
  );
}
