import type { BoardRate, DailyRate, NewsStory } from "./rate-board";

/** What the website's own API sends to the browser. Nothing here names a supplier or a backend address. */
export interface NextRate {
  status: "EXPERIMENTAL" | "COLLECTING" | "WORLD_PRICE_TOO_OLD" | "SUNDAY";
  training_rows: number;
  required_rows: number;
  current_rate: number | null;
  world_price_at: string | null;
  estimate: number | null;
  likely_low: number | null;
  likely_high: number | null;
  all_tests: {
    tests: number;
    average_error: number;
    average_error_if_unchanged: number;
    direction_right: number;
    direction_tests: number;
  } | null;
  /** How many rupees the day's news moves the estimate, or null when there is no estimate or no news. */
  news_push: number | null;
  /** The most it could ever move it. */
  news_limit: number | null;
  /** How far the world price in rupees has moved since the current rate came out. */
  world_change_pct: number | null;
  days: Array<{ date: string; rate: number; change: number; estimate: number | null; news_up: number | null; news_down: number | null }>;
}

export interface LiveData {
  /** When the server put this together, in milliseconds. */
  at: number;
  /** False when the server could not refresh the prices, so they may be old. */
  ok: boolean;
  /** Whether the market is trading, and when its prices last moved. Null when the live prices can't be read. */
  market: { open: boolean; movedAt: number | null } | null;
  rates: BoardRate[];
  /** Seconds the page should wait before it asks again. */
  every?: number;
}

export interface SiteData extends LiveData {
  daily: Record<string, DailyRate[]>;
  grt: { rows: Array<{ label: string; price: number }>; checkedAt: number } | null;
  next: NextRate | null;
  news: { stories: NewsStory[]; silver: NewsStory[]; other: NewsStory[]; scanned: number; collectedAt: string | null } | null;
}

/** See TRAP_PATH in lib/server/bots.ts. */
export const TRAP_LINK = "/rates-export";
