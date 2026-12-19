import { useState } from "react";
import { LuArrowLeft } from "react-icons/lu";
import GameGrid from "../components/GameGrid";
import { field } from "../components/ui";
import { usePaged } from "../lib/usePaged";

export const SECTIONS: Record<string, { title: string; blurb: string; sort?: string }> = {
  popular: { title: "Most Popular", blurb: "Ranked by players online right now, then by Steam's top sellers." },
  top_rated: { title: "Top Rated", blurb: "Highest user ratings, adjusted so games with few reviews don't rank above proven ones." },
  trending: { title: "Trending Games", blurb: "Popular new releases and games gaining attention now." },
  deals: { title: "Best Deals", blurb: "Biggest current discounts, by percent off and amount saved." },
  recent: { title: "Recently Discounted", blurb: "Games whose current discount started most recently." },
  steam_free: { title: "Free to Keep", blurb: "Paid Steam games that are 100% off right now. Add them to your library before the sale ends." },
  epic_free: { title: "Free Games", blurb: "Epic's free games: claim the current ones before they end, and see what's coming next." },
  epic_popular: { title: "Most Popular", blurb: "Epic Games Store's own popularity ranking for your country." },
  epic_deals: { title: "Best Deals", blurb: "Biggest current discounts on Epic Games Store, by percent off and amount saved." },
  epic_new: { title: "New Releases", blurb: "The latest games released on Epic Games Store." },
};

const SORTS = [["", "Default order"], ["popularity", "Popularity"], ["rating", "User rating"], ["price", "Price: low to high"], ["discount", "Biggest discount"], ["release", "Release date"]];

export function Controls({ sort, setSort, sale, setSale, rating, setRating, epic }: any) {
  const sorts = epic ? SORTS.filter(([v]) => !["rating", "popularity"].includes(v)) : SORTS;
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label className="flex items-center gap-2 text-sm text-muted">Sort
        <select className={`${field} !w-auto`} value={sort} onChange={(e) => setSort(e.target.value)}>{sorts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
      </label>
      {!epic && <label className="flex items-center gap-2 text-sm text-muted">Rating
        <select className={`${field} !w-auto`} value={rating} onChange={(e) => setRating(e.target.value)}>
          <option value="">Any</option><option value="70">70% and up</option><option value="80">80% and up</option><option value="90">90% and up</option>
        </select>
      </label>}
      <label className="flex items-center gap-2 text-sm text-muted cursor-pointer"><input type="checkbox" className="size-4 accent-[#2f7bff]" checked={sale} onChange={(e) => setSale(e.target.checked)} />On sale only</label>
    </div>
  );
}

export function useControls() {
  const [sort, setSort] = useState(""); const [sale, setSale] = useState(false); const [rating, setRating] = useState("");
  return { sort, setSort, sale, setSale, rating, setRating, params: { sort, on_sale: sale ? 1 : undefined, min_rating: rating } };
}

export default function Section({ id, query }: { id: string; query: string }) {
  const meta = SECTIONS[id] ?? SECTIONS.popular;
  const c = useControls();
  const s = usePaged({ section: SECTIONS[id] ? id : "popular", q: query, ...c.params });
  return (
    <div className="space-y-5">
      <div>
        <a href="#/" className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg mb-3"><LuArrowLeft size={15} />Discover</a>
        <h2 className="text-2xl font-semibold tracking-tight">{meta.title}</h2>
        <p className="text-sm text-muted mt-1 max-w-xl">{meta.blurb}</p>
      </div>
      <Controls {...c} epic={id.startsWith("epic_")} />
      <GameGrid s={s} />
    </div>
  );
}
