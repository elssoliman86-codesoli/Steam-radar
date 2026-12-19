import { useEffect, useRef, useState } from "react";
import { LuCircleCheck, LuLibraryBig, LuLoaderCircle } from "react-icons/lu";
import { api, qs } from "../lib/api";
import { bridge } from "../lib/bridge";
import { useApp } from "../lib/store";
import type { Game } from "../lib/types";

/** Is this game free to keep right now (a 100% sale on Steam, a free window on Epic)? */
export function freeNow(g: Pick<Game, "store" | "free_kind" | "final" | "initial" | "discount">): boolean {
  if (g.store === "epic") return g.free_kind === "now";
  return g.final === 0 && (g.initial ?? 0) > 0 && g.discount === 100;
}

const STORE_NAME = { steam: "Steam", epic: "Epic Games" } as const;

/** One tap adds a free game to the signed-in account. Epic hands over to the app's own claim page. */
export function AddToLibrary({ game, className = "", compact = false, onAdded }: { game: Game; className?: string; compact?: boolean; onAdded?: () => void }) {
  const { country, toast } = useApp();
  const [state, setState] = useState<"idle" | "working" | "waiting" | "done">(game.owned ? "done" : "idle");
  const timer = useRef<number>();
  useEffect(() => () => window.clearInterval(timer.current), []);
  useEffect(() => { if (game.owned) setState("done"); }, [game.owned]);

  const finish = (msg: string) => { window.clearInterval(timer.current); setState("done"); toast(msg); onAdded?.(); };
  async function click() {
    setState("working");
    try {
      const r = await api<{ status: string; claim_id?: number }>(`/api/games/${game.appid}/claim`, { method: "POST", body: { country } });
      if (r.status === "claimed") return finish(`Added to your ${STORE_NAME[game.store]} library`);
      if (r.status === "owned") return finish("Already in your library");
      const b = bridge();
      if (!b?.claimEpicOne || r.claim_id == null) { setState("idle"); toast("Claiming on Epic works in the Steam Radar Android app.", "error"); return; }
      setState("waiting");
      b.claimEpicOne(r.claim_id);
      const until = Date.now() + 5 * 60 * 1000;
      timer.current = window.setInterval(async () => {
        try {
          const d = await api<{ game: Game }>(`/api/games/${game.appid}?${qs({ country })}`);
          if (d.game.owned) finish("Added to your Epic Games library");
        } catch { /* keep waiting */ }
        if (Date.now() > until) { window.clearInterval(timer.current); setState("idle"); }
      }, 3000);
    } catch (e) { setState("idle"); toast((e as Error).message, "error"); }
  }

  const base = `inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-semibold transition-colors ${className}`;
  if (state === "done") return <span className={`${base} bg-neon/15 text-neon`}><LuCircleCheck size={15} />In your library</span>;
  const busy = state !== "idle";
  return (
    <button onClick={click} disabled={busy} title={compact ? "Add to Library" : undefined}
      className={`${base} bg-neon text-ink hover:brightness-110 disabled:opacity-70`}>
      {busy ? <LuLoaderCircle size={15} className="animate-spin" /> : <LuLibraryBig size={15} />}
      {state === "waiting" ? "Claiming in the app…" : state === "working" ? "Adding…" : "Add to Library"}
    </button>
  );
}

/** Per-game switch: add it to my account by itself the moment it becomes free. */
export function AutoAdd({ game, onChange }: { game: Game; onChange?: (v: boolean) => void }) {
  const { toast } = useApp();
  const [on, setOn] = useState(!!game.auto_add);
  const [busy, setBusy] = useState(false);
  useEffect(() => setOn(!!game.auto_add), [game.auto_add, game.appid]);
  if (game.owned) return null;
  async function flip(v: boolean) {
    setBusy(true);
    try {
      await api(`/api/games/${game.appid}/auto-add`, { method: "PUT", body: { enabled: v } });
      setOn(v); onChange?.(v);
      toast(v ? "Will be added to your library if it becomes free" : "Automatic add turned off");
    } catch (e) { toast((e as Error).message, "error"); } finally { setBusy(false); }
  }
  return (
    <label className="flex items-start gap-3 text-sm">
      <input type="checkbox" className="mt-1 size-4 accent-[#2f7bff]" checked={on} disabled={busy} onChange={(e) => flip(e.target.checked)} />
      <span>Add to my library automatically if it becomes free
        <span className="block text-xs text-muted">Uses your signed-in {STORE_NAME[game.store]} account. Nothing is ever bought.</span></span>
    </label>
  );
}
