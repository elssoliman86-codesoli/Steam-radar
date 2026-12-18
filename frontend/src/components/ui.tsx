import { ReactNode, useEffect, useRef } from "react";
import { LuCircleAlert, LuCheck, LuRadar, LuRefreshCw } from "react-icons/lu";
import { useApp } from "../lib/store";

export function Logo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="14" fill="#111827" />
      <g fill="none" stroke="#2F7BFF" strokeWidth="2.4">
        <circle cx="32" cy="32" r="22" opacity=".55" /><circle cx="32" cy="32" r="14" opacity=".75" /><circle cx="32" cy="32" r="6" />
      </g>
      <g className="radar-sweep">
        <path d="M32 32 L32 10 A22 22 0 0 1 51.1 21 Z" fill="#2F7BFF" opacity=".35" />
        <path d="M32 32 L51.1 21" stroke="#2F7BFF" strokeWidth="2.4" strokeLinecap="round" />
      </g>
      <circle cx="43" cy="19" r="3.6" fill="#3DFF8B" />
    </svg>
  );
}

export function Toasts() {
  const { toasts } = useApp();
  return (
    <div className="fixed bottom-20 lg:bottom-6 right-4 left-4 sm:left-auto z-[60] flex flex-col gap-2 items-end pointer-events-none" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`fade-in pointer-events-auto flex items-start gap-2.5 max-w-md rounded-xl border px-4 py-3 text-sm shadow-xl ${t.kind === "error" ? "bg-[#2a1519] border-bad/40 text-[#ffd5d5]" : "bg-raised border-edge"}`}>
          {t.kind === "error" ? <LuCircleAlert className="mt-0.5 shrink-0 text-bad" size={16} /> : <LuCheck className="mt-0.5 shrink-0 text-neon" size={16} />}
          <span>{t.text}</span>
        </div>
      ))}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton rounded-xl ${className}`} />;
}

export function CardSkeleton() {
  return (
    <div className="w-full rounded-2xl bg-panel border border-edge overflow-hidden">
      <Skeleton className="aspect-[460/215] rounded-none" />
      <div className="p-3.5 space-y-2.5"><Skeleton className="h-4 w-3/4" /><Skeleton className="h-3 w-1/2" /><Skeleton className="h-8 w-full" /></div>
    </div>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-edge py-14 px-6 text-center">
      <div className="mx-auto mb-4 grid size-12 place-items-center rounded-full bg-panel text-muted">{icon ?? <LuRadar size={22} />}</div>
      <h3 className="font-semibold">{title}</h3>
      {children && <div className="mt-1.5 text-sm text-muted max-w-md mx-auto">{children}</div>}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-2xl border border-bad/30 bg-[#1c1216] p-5 flex items-start gap-3">
      <LuCircleAlert className="text-bad mt-0.5 shrink-0" size={18} />
      <div className="flex-1 text-sm">
        <p className="font-medium text-[#ffd5d5]">Couldn't load this</p>
        <p className="text-muted mt-0.5">{message}</p>
      </div>
      {onRetry && <button onClick={onRetry} className="shrink-0 inline-flex items-center gap-1.5 rounded-lg bg-raised px-3 py-1.5 text-sm hover:bg-edge"><LuRefreshCw size={14} />Retry</button>}
    </div>
  );
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const prev = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>("input,select,button")?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    document.body.style.overflow = "hidden";
    return () => { window.removeEventListener("keydown", key); document.body.style.overflow = ""; prev?.focus(); };
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 grid items-end sm:place-items-center bg-black/70 fade-in" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} className="modal-in w-full sm:max-w-md bg-panel border border-edge rounded-t-3xl sm:rounded-2xl max-h-[92vh] overflow-y-auto">
        {children}
      </div>
    </div>
  );
}

export const field = "w-full rounded-xl bg-ink border border-edge px-3.5 py-2.5 text-sm text-fg placeholder:text-dim focus:border-blue focus:outline-none";
export const btnPrimary = "inline-flex items-center justify-center gap-2 rounded-xl bg-blue px-4 py-2.5 text-sm font-semibold text-white hover:bg-[#4a8dff] disabled:opacity-50 disabled:cursor-not-allowed transition-colors";
export const btnGhost = "inline-flex items-center justify-center gap-2 rounded-xl bg-raised px-4 py-2.5 text-sm font-medium hover:bg-edge transition-colors disabled:opacity-50";
