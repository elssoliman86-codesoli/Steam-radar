import { useEffect, useState } from "react";
import { LuBell, LuSend, LuSmartphone } from "react-icons/lu";
import Accounts from "../components/Accounts";
import { getLang, setLang } from "../lib/i18n";
import { btnGhost, btnPrimary, field } from "../components/ui";
import { api } from "../lib/api";
import { dateTime } from "../lib/format";
import { bridge } from "../lib/bridge";
import { useApp } from "../lib/store";
import type { AppNotification, Settings } from "../lib/types";

const INTERVALS = [[15, "Every 15 minutes"], [30, "Every 30 minutes"], [60, "Every hour"], [120, "Every 2 hours"], [360, "Every 6 hours"], [720, "Every 12 hours"], [1440, "Once a day"]] as const;

async function enablePush(): Promise<string> {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) throw new Error("This browser doesn't support push notifications.");
  const { key } = await api<{ key: string | null }>("/api/push/key");
  if (!key) throw new Error("Web Push isn't available on this server.");
  if ((await Notification.requestPermission()) !== "granted") throw new Error("Notifications are blocked. Allow them in your browser's site settings.");
  const reg = await navigator.serviceWorker.ready;
  const pad = "=".repeat((4 - (key.length % 4)) % 4);
  const raw = atob((key + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const sub = (await reg.pushManager.getSubscription()) ?? await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, (c) => c.charCodeAt(0)) });
  await api("/api/push/subscribe", { method: "POST", body: sub.toJSON() });
  return "Browser notifications are on.";
}

export default function SettingsPage() {
  const { toast } = useApp();
  const [s, setS] = useState<Settings | null>(null);
  const [interval, setIntervalMin] = useState(60);
  const [token, setToken] = useState(""); const [chat, setChat] = useState("");
  const [busy, setBusy] = useState("");
  const [alerts, setAlerts] = useState<AppNotification[]>([]);

  const load = () => api<Settings>("/api/settings").then((d) => { setS(d); setIntervalMin(d.check_interval_minutes); setChat(d.telegram_chat_id); }).catch((e) => toast(e.message, "error"));
  useEffect(() => { load(); api<{ items: AppNotification[] }>("/api/notifications").then((d) => setAlerts(d.items)).catch(() => {}); }, []);

  async function run(name: string, fn: () => Promise<string | void>) {
    setBusy(name);
    try { const m = await fn(); if (m) toast(m); } catch (e) { toast((e as Error).message, "error"); } finally { setBusy(""); }
  }
  const save = (body: object, msg: string) => run("save", async () => { setS(await api<Settings>("/api/settings", { method: "PUT", body })); setToken(""); return msg; });

  if (!s) return <p className="text-sm text-muted">Loading settings…</p>;
  return (
    <div className="max-w-2xl space-y-6">
      <Card title="Language" sub="Choose the language of the app's menus and messages. Game names and store descriptions stay as the store writes them.">
        <div role="radiogroup" aria-label="Language" className="flex gap-2" data-no-translate>
          {([["en", "English"], ["ar", "العربية"]] as const).map(([v, label]) => (
            <button key={v} role="radio" aria-checked={getLang() === v} onClick={() => setLang(v)}
              className={`rounded-lg px-4 py-2 text-sm font-medium ${getLang() === v ? "bg-blue text-white" : "bg-raised text-muted hover:text-fg"}`}>{label}</button>
          ))}
        </div>
      </Card>

      <Card title="Accounts" sub="Sign in to Steam and Epic Games to see everything you own in one Library and get free games added automatically.">
        <Accounts />
      </Card>

      <Card title="Price checks" sub="How often Steam Radar re-checks every game on your Watchlist.">
        <div className="flex gap-2">
          <select className={field} value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))}>{INTERVALS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <button className={btnPrimary} disabled={busy === "save" || interval === s.check_interval_minutes} onClick={() => save({ check_interval_minutes: interval }, "Check interval saved")}>Save</button>
        </div>
        {s.device && <p className="mt-2 text-xs text-dim">On Android the system decides the exact moment and may delay checks to save battery, so the shortest reliable gap is about 15 minutes.</p>}
      </Card>

      <Card title="Telegram alerts" sub={s.telegram_configured ? "Connected. Alerts are sent to your Telegram chat." : "Get alerts in Telegram, even when the app is closed."}>
        <ol className="mb-4 list-decimal space-y-1 pl-5 text-sm text-muted">
          <li>In Telegram, message <b className="text-fg">@BotFather</b> and send /newbot. Copy the bot token it gives you.</li>
          <li>Open your new bot and press Start, then message <b className="text-fg">@userinfobot</b> to get your chat ID.</li>
          <li>Paste both below and press Send test message.</li>
        </ol>
        <div className="space-y-3">
          <input className={field} type="password" autoComplete="off" placeholder={s.telegram_configured ? "Bot token saved (paste a new one to replace it)" : "Bot token, like 123456:ABC-DEF…"} value={token} onChange={(e) => setToken(e.target.value)} />
          <input className={field} inputMode="numeric" placeholder="Chat ID" value={chat} onChange={(e) => setChat(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            <button className={btnPrimary} disabled={busy === "save" || (!token && chat === s.telegram_chat_id)} onClick={() => save({ telegram_token: token || undefined, telegram_chat_id: chat }, "Telegram settings saved")}>Save</button>
            <button className={btnGhost} disabled={!s.telegram_configured || busy === "test"} onClick={() => run("test", async () => { await api("/api/telegram/test", { method: "POST" }); return "Test message sent. Check Telegram."; })}><LuSend size={14} />Send test message</button>
            {s.telegram_configured && <button className={btnGhost} onClick={() => save({ telegram_clear: true }, "Telegram disconnected")}>Disconnect</button>}
          </div>
        </div>
      </Card>

      <Card title="Notifications on this device" sub={s.device ? "Alerts appear as Android notifications." : "Get alerts in this browser or installed app."}>
        {s.device ? (
          <button className={btnPrimary} onClick={() => bridge()?.requestNotifications?.()}><LuSmartphone size={15} />Allow Android notifications</button>
        ) : (
          <button className={btnPrimary} disabled={busy === "push"} onClick={() => run("push", enablePush)}><LuBell size={15} />Enable browser notifications</button>
        )}
      </Card>

      <Card title="Recent alerts" sub="The last alerts Steam Radar created.">
        {alerts.length ? <ul className="divide-y divide-edge">{alerts.map((a) => (
          <li key={a.id} className="py-3"><p className="whitespace-pre-line text-sm">{a.body.split("\n\n")[0]}</p>
            <p className="mt-1 flex items-center gap-3 text-xs text-dim">{dateTime(a.created_at)}<a className="text-blue hover:underline" href={a.url} target="_blank" rel="noopener noreferrer">Open on Steam</a></p></li>))}</ul>
          : <p className="text-sm text-muted">No alerts yet. They appear here when a price reaches your target.</p>}
      </Card>
    </div>
  );
}

function Card({ title, sub, children }: { title: string; sub: string; children: React.ReactNode }) {
  return <section className="rounded-2xl border border-edge bg-panel p-5"><h2 className="font-semibold">{title}</h2><p className="mb-4 mt-0.5 text-sm text-muted">{sub}</p>{children}</section>;
}
