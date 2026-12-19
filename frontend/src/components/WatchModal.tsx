import { FormEvent, useEffect, useMemo, useState } from "react";
import { LuInfo, LuX } from "react-icons/lu";
import { api, qs } from "../lib/api";
import { amount, money } from "../lib/format";
import { useApp } from "../lib/store";
import type { Game } from "../lib/types";
import { Cover, Price } from "./GameCard";
import { AutoAdd } from "./LibraryButtons";
import { btnGhost, btnPrimary, field, Modal } from "./ui";

export default function WatchModal() {
  const { watchTarget, closeWatch, countries, country: current, reloadWatches, toast, rates } = useApp();
  if (!watchTarget) return null;
  const { game, edit } = watchTarget;
  return <Inner key={`${game.appid}-${edit?.id ?? "new"}`} game={game} edit={edit} {...{ closeWatch, countries, current, reloadWatches, toast, rates }} />;
}

function Inner({ game, edit, closeWatch, countries, current, reloadWatches, toast, rates }: any) {
  const [country, setCountry] = useState<string>(edit?.country ?? current);
  const [mode, setMode] = useState<"target" | "any_drop">(edit?.mode ?? "target");
  const [target, setTarget] = useState<string>(edit?.target != null ? String(edit.target) : "");
  const [cur, setCur] = useState<string>(edit?.target_currency ?? "");
  const [live, setLive] = useState<Game | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const c = countries.find((x: any) => x.code === country);
  useEffect(() => {
    const ac = new AbortController();
    setLive(null);
    api<{ game: Game }>(`/api/games/${game.appid}?${qs({ country })}`, { signal: ac.signal })
      .then((d) => { setLive(d.game); setError(null); })
      .catch((e) => e.name !== "AbortError" && setError(e.message));
    return () => ac.abort();
  }, [game.appid, country]);

  const steamCur = live?.currency ?? (game.store === "epic" ? null : c?.steam_currency) ?? null;
  const storeLabel = game.store === "epic" ? "Epic Games" : "Steam";
  const options = useMemo(() => {
    const set = new Set<string>();
    if (steamCur) set.add(steamCur);
    if (c?.local_currency && rates[c.local_currency]) set.add(c.local_currency);
    return [...set];
  }, [steamCur, c, rates]);
  useEffect(() => { if (options.length && !options.includes(cur)) setCur(options[0]); }, [options, cur]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const body = { appid: game.appid, country, mode, target: mode === "target" ? Number(target) : null, target_currency: mode === "target" ? cur : null };
      if (edit) await api(`/api/watchlist/${edit.id}`, { method: "PATCH", body });
      else await api("/api/watchlist", { method: "POST", body });
      await reloadWatches();
      toast(edit ? "Watch updated" : `Watching ${game.name}`);
      closeWatch();
    } catch (err) { setError((err as Error).message); } finally { setBusy(false); }
  }

  const num = Number(target);
  const converted = live?.final != null && live.currency && cur && cur !== live.currency && rates[cur] && rates[live.currency]
    ? (live.final / 100) / rates[live.currency] * rates[cur] : null;
  const already = live?.final != null && mode === "target" && target && cur === live.currency && num >= live.final / 100;

  return (
    <Modal title={edit ? "Edit watch" : "Add to Watchlist"} onClose={closeWatch}>
      <form onSubmit={submit}>
        <div className="flex items-center justify-between px-5 pt-5">
          <h2 className="text-lg font-semibold">{edit ? "Edit watch" : "Add to Watchlist"}</h2>
          <button type="button" onClick={closeWatch} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-muted hover:bg-raised"><LuX size={18} /></button>
        </div>
        <div className="flex gap-3.5 px-5 py-4">
          <Cover game={game} className="w-32 shrink-0 rounded-lg aspect-[460/215]" />
          <div className="min-w-0 space-y-1.5">
            <p className="font-medium leading-snug line-clamp-2">{game.name}</p>
            {live ? <Price game={live} /> : <span className="text-sm text-dim">Loading price…</span>}
          </div>
        </div>
        <div className="space-y-4 px-5 pb-5">
          <label className="block space-y-1.5">
            <span className="text-sm text-muted">Country</span>
            <select className={field} value={country} onChange={(e) => setCountry(e.target.value)} disabled={!!edit}>
              {countries.map((x: any) => <option key={x.code} value={x.code}>{x.name}</option>)}
            </select>
          </label>
          <fieldset className="space-y-2">
            <legend className="text-sm text-muted mb-1.5">Alert me</legend>
            {([["target", "When the price reaches my target or lower"], ["any_drop", "When the price drops at all"]] as const).map(([v, label]) => (
              <label key={v} className={`flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-sm cursor-pointer ${mode === v ? "border-blue bg-blue-soft/50" : "border-edge hover:border-[#35466a]"}`}>
                <input type="radio" name="mode" className="accent-[#2f7bff]" checked={mode === v} onChange={() => setMode(v)} />{label}
              </label>
            ))}
          </fieldset>
          {mode === "target" && (
            <div className="space-y-1.5">
              <label htmlFor="target" className="text-sm text-muted">Target price</label>
              <div className="flex gap-2">
                <input id="target" className={field} inputMode="decimal" type="number" min="0" step="any" placeholder="e.g. 500" required value={target} onChange={(e) => setTarget(e.target.value)} />
                <select aria-label="Currency" className={`${field} !w-28`} value={cur} onChange={(e) => setCur(e.target.value)}>
                  {options.map((o: string) => <option key={o}>{o}</option>)}
                </select>
              </div>
              {steamCur && c && c.local_currency !== steamCur && (
                <p className="flex gap-1.5 text-xs text-dim"><LuInfo size={13} className="mt-0.5 shrink-0" />{storeLabel} sells in {steamCur} in {c.name}. A target in {c.local_currency} is compared using the latest exchange rate.</p>
              )}
              {converted != null && <p className="text-xs text-muted">Now ≈ {amount(converted, cur)}</p>}
              {already && <p className="text-xs text-warn">The price is already at or below this target, so you'll be alerted right away.</p>}
            </div>
          )}
          {!edit && live && <AutoAdd game={live} />}
          {error && <p role="alert" className="rounded-lg bg-[#2a1519] px-3 py-2 text-sm text-[#ffd5d5]">{error}</p>}
          <div className="flex gap-2 pt-1">
            <button type="button" className={btnGhost} onClick={closeWatch}>Cancel</button>
            <button className={`${btnPrimary} flex-1`} disabled={busy || (mode === "target" && !(num > 0))}>{busy ? "Saving…" : edit ? "Save changes" : "Add to Watchlist"}</button>
          </div>
          {live?.final != null && <p className="text-center text-[11px] text-dim">Current price {money(live.final, live.currency)} · checked automatically on your schedule</p>}
        </div>
      </form>
    </Modal>
  );
}
