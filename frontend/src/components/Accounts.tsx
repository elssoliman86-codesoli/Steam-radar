import { useCallback, useEffect, useRef, useState } from "react";
import { LuLogIn, LuLogOut, LuRefreshCw, LuShieldCheck, LuTriangleAlert } from "react-icons/lu";
import { api } from "../lib/api";
import { bridge } from "../lib/bridge";
import { ago } from "../lib/format";
import { useApp } from "../lib/store";
import type { Account, AccountsResponse, Store } from "../lib/types";
import { StoreBadge } from "./GameCard";
import { btnGhost, btnPrimary } from "./ui";

const NAMES: Record<Store, string> = { steam: "Steam", epic: "Epic Games" };

export default function Accounts() {
  const { toast } = useApp();
  const [data, setData] = useState<AccountsResponse | null>(null);
  const [busy, setBusy] = useState("");
  const waiting = useRef<Store | null>(null);

  const load = useCallback(() => api<AccountsResponse>("/api/accounts").then((d) => { setData(d); return d; }).catch((e) => { toast(e.message, "error"); return null; }), [toast]);
  useEffect(() => { load(); }, [load]);

  // while a sign-in page is open, or a library is still being read, keep checking
  const reading = data?.accounts.some((a) => a.connected && a.status === "ok" && !a.synced_at);
  useEffect(() => {
    if (!reading && !waiting.current) return;
    const t = setInterval(async () => {
      const d = await load();
      if (d && waiting.current && d.accounts.find((a) => a.store === waiting.current)?.connected) { toast(`${NAMES[waiting.current]} connected`); waiting.current = null; }
    }, 2500);
    const stop = setTimeout(() => { waiting.current = null; }, 5 * 60 * 1000);
    return () => { clearInterval(t); clearTimeout(stop); };
  }, [reading, load, toast, data]);
  useEffect(() => { const on = () => { if (!document.hidden) load(); }; document.addEventListener("visibilitychange", on); return () => document.removeEventListener("visibilitychange", on); }, [load]);

  async function call(key: string, fn: () => Promise<unknown>, ok?: string) {
    setBusy(key);
    try { await fn(); await load(); if (ok) toast(ok); } catch (e) { toast((e as Error).message, "error"); } finally { setBusy(""); }
  }
  function signIn(store: Store) {
    const b = bridge();
    if (!b?.signIn) { toast("Signing in is available in the Android app.", "error"); return; }
    waiting.current = store;
    b.signIn(store);
    load();
  }

  if (!data) return <p className="text-sm text-muted">Loading accounts…</p>;
  return (
    <div className="space-y-4">
      {data.accounts.map((a) => <Row key={a.store} a={a} device={data.device} busy={busy}
        onSignIn={() => signIn(a.store)}
        onOut={() => call("out" + a.store, async () => { bridge()?.signOut?.(a.store); await api(`/api/accounts/${a.store}`, { method: "DELETE" }); }, `Signed out of ${NAMES[a.store]}`)}
        onSync={() => call("sync" + a.store, () => api(`/api/accounts/${a.store}/sync`, { method: "POST" }), "Updating your library…")}
        onAuto={(v) => call("auto" + a.store, () => api(`/api/accounts/${a.store}`, { method: "PUT", body: { auto_claim: v } }))} />)}
      <p className="flex gap-2 text-xs text-dim"><LuShieldCheck size={14} className="mt-0.5 shrink-0" />
        You sign in on the store's own page, so Steam Radar never sees your password. Only the signed-in session is kept, on this device. Sign out here to delete it.</p>
    </div>
  );
}

function Row({ a, device, busy, onSignIn, onOut, onSync, onAuto }: { a: Account; device: boolean; busy: string; onSignIn: () => void; onOut: () => void; onSync: () => void; onAuto: (v: boolean) => void }) {
  const name = NAMES[a.store];
  const expired = a.connected && a.status === "expired";
  return (
    <div className="rounded-xl border border-edge bg-ink p-4">
      <div className="flex items-center gap-3">
        <StoreBadge store={a.store} always />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{a.connected ? a.display : name}</p>
          <p className="text-xs text-muted">
            {!a.connected ? "Not signed in" : expired ? "Sign-in expired" : !a.synced_at ? "Reading your library…" : `${a.count ?? 0} games · updated ${ago(a.synced_at)}`}
          </p>
        </div>
        {(!a.connected || expired) && <button className={btnPrimary} disabled={!device} onClick={onSignIn}><LuLogIn size={15} />{expired ? "Sign in again" : "Sign in"}</button>}
      </div>
      {!device && !a.connected && <p className="mt-3 text-xs text-dim">Signing in works in the Steam Radar Android app.</p>}
      {expired && <p className="mt-3 flex items-start gap-2 text-xs text-warn"><LuTriangleAlert size={14} className="mt-0.5 shrink-0" />{a.error || `${name} asked you to sign in again.`}</p>}
      {a.connected && !expired && (
        <div className="mt-4 space-y-3">
          <label className="flex items-start gap-3 text-sm">
            <input type="checkbox" className="mt-1 size-4 accent-[#2f7bff]" checked={a.auto_claim} disabled={busy === "auto" + a.store} onChange={(e) => onAuto(e.target.checked)} />
            <span>Claim free games automatically
              <span className="block text-xs text-muted">{a.store === "steam"
                ? "Only games that are 100% off right now. Nothing is ever bought."
                : "Free weekly games are lined up for you. Tap Claim in Library to add them."}</span></span>
          </label>
          <div className="flex flex-wrap gap-2">
            <button className={btnGhost} disabled={busy === "sync" + a.store || !a.synced_at} onClick={onSync}><LuRefreshCw size={14} />Update library</button>
            <button className={btnGhost} disabled={busy === "out" + a.store} onClick={onOut}><LuLogOut size={14} />Sign out</button>
          </div>
        </div>
      )}
      {expired && <div className="mt-3"><button className={btnGhost} onClick={onOut}><LuLogOut size={14} />Sign out</button></div>}
    </div>
  );
}
