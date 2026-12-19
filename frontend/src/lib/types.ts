export type Store = "steam" | "epic";
export interface Country { code: string; name: string; local_currency: string; steam_currency: string | null }
export interface Game {
  appid: number; name: string; image: string | null;
  store: Store; slug: string | null; developer: string | null;
  free_kind: "now" | "upcoming" | null; free_start: number | null; free_end: number | null;
  review_percent: number | null; review_count: number | null;
  release_date: string | null; release_ts: number | null; players: number | null;
  currency: string | null; final: number | null; initial: number | null; discount: number | null;
  discount_since: number | null; price_at: number | null; lowest: number | null;
  owned?: boolean; auto_add?: boolean;
}
export interface GamePage { items: Game[]; total: number; page: number; has_more: boolean }
export interface Status {
  refreshing: boolean; catalog_at: number | null; error: string | null;
  last_check: number | null; now: number; stale_after: number;
}
export type WatchState = "reached" | "dropped" | "waiting" | "unavailable";
export interface Watch {
  id: number; appid: number; country: string; country_name: string; local_currency: string;
  mode: "target" | "any_drop"; target: number | null; target_currency: string | null;
  name: string; image: string | null; store: Store; slug: string | null;
  final: number | null; initial: number | null; discount: number | null;
  price_currency: string | null; price_at: number | null; checked_at: number | null; error: string | null;
  current: number | null; difference: number | null; state: WatchState; added_price: number | null;
}
export interface GameDetail {
  game: Game;
  details: { name: string; description: string; developers: string[]; genres: string[]; release_date: string | null; is_free: boolean; metacritic: number | null } | null;
  history: { currency: string; final: number; discount: number; recorded_at: number }[];
  error: string | null;
}
export interface Settings { check_interval_minutes: number; telegram_configured: boolean; telegram_chat_id: string; device: boolean }
export interface AppNotification { id: number; title: string; body: string; url: string; created_at: number }

export interface Account { store: Store; connected: boolean; auto_claim: boolean; display?: string; status?: "ok" | "expired"; error?: string | null; connected_at?: number; synced_at?: number | null; count?: number }
export interface LibraryItem { store: Store; item_id: string; name: string; image: string | null; appid: number | null; source: "synced" | "claimed"; first_seen: number }
export interface Claim { id: number; store: Store; appid: number; title: string; status: "claimed" | "failed" | "needs_user"; message: string | null; url: string | null; window_end: number; updated_at: number }
export interface PendingClaim { id: number; appid: number; title: string; url: string; window_end: number }
export interface LibraryResponse { items: LibraryItem[]; total: number; page: number; pages: number; counts: Partial<Record<Store, number>>; claims?: Claim[]; pending?: PendingClaim[]; accounts?: Account[]; device?: boolean }
export interface AccountsResponse { device: boolean; accounts: Account[]; pending: number }
