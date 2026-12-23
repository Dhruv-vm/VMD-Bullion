import { type BoardRate, type DailyRate, type LiveUpdate, type NewsStory, applyLiveUpdates, grtRows, parseTime } from "../rate-board";
import type { LiveData, NextRate, SiteData } from "../site";
import { cached } from "./cache";

/*
 * Runs on the server only. It reads the backend, keeps the fields the page shows, and renames everything, so what
 * reaches a browser carries no supplier names, source links or internal ids.
 */

const BACKEND = (process.env.BACKEND_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const SECOND = 1000;
const MINUTE = 60 * SECOND;

const PUBLIC_IDS: Record<string, string> = {
  MJDTA_GOLD_22K: "rate_22k",
  MJDTA_GOLD_22K_GST: "rate_22k_gst",
  MJDTA_SILVER: "rate_silver",
  MJDTA_SILVER_GST: "rate_silver_gst",
  LBMA_GOLD_AM_USD: "london_gold_am",
  LBMA_GOLD_PM_USD: "london_gold_pm",
  LBMA_SILVER_USD: "london_silver",
  KJPL_SPOT_GOLD_USD: "world_gold",
  KJPL_SPOT_SILVER_USD: "world_silver",
  KJPL_SPOT_USDINR: "dollar",
  KJPL_GOLDDEC_INR_10G: "contract_gold",
  KJPL_SILVERDEC_INR_1KG: "contract_silver",
  GOLD_1KG_9999: "bar_1kg",
  GOLD_100G_999: "bar_100g",
};

async function read<T>(path: string): Promise<T> {
  const res = await fetch(`${BACKEND}${path}`, { cache: "no-store", signal: AbortSignal.timeout(20 * SECOND) });
  if (!res.ok) throw new Error(`Backend answered ${res.status} for ${path}`);
  return (await res.json()) as T;
}

export function publicRate(rate: BoardRate): BoardRate | null {
  const id = PUBLIC_IDS[rate.product_id];
  if (!id) return null;
  return {
    product_id: id,
    city_code: rate.city_code,
    latest_price: rate.latest_price,
    buy_price: rate.buy_price ?? null,
    source_published_at: rate.source_published_at ?? null,
    last_collected_at: rate.last_collected_at ?? null,
    ...(rate.day_high === undefined || rate.day_low === undefined ? {} : { day_high: rate.day_high, day_low: rate.day_low, day_checks: rate.day_checks }),
  };
}

const board = () => cached("board", 30 * SECOND, 3 * MINUTE, async () => (await read<{ city_rates: BoardRate[] }>("/api/bullion/dashboard?city=CHENNAI&history_limit=1")).city_rates);
const live = () => cached("live", 3 * SECOND, 3 * SECOND, () => read<LiveUpdate[]>("/api/bullion/live-rates"));
const daily = () => cached("daily", MINUTE, 5 * MINUTE, () => read<Record<string, DailyRate[]>>("/api/bullion/daily-rates"));
const grt = () => cached("grt", 2 * MINUTE, 10 * MINUTE, () => read<Array<{ canonical_product_id: string; price_per_gram: number; observed_at: string }>>("/api/bullion/provider-rates?provider=grt"));
const next = () => cached("next", MINUTE, 5 * MINUTE, () => read<NextRate & { news_test: { tests: number } | null }>("/api/predictions/next-rate"));
const news = () =>
  cached("news", 2 * MINUTE, 10 * MINUTE, () =>
    read<{ total_fresh_scanned: number; representative_articles: NewsStory[]; last_collected_at: string | null }>("/api/news/live-signal?window_hours=24")
  );

export async function getLive(): Promise<LiveData> {
  let ok = true;
  const [saved, moving] = await Promise.all([
    board().catch(() => ((ok = false), null)),
    live().catch(() => ((ok = false), null)),
  ]);
  const now = Date.now();
  if (saved && now - saved.at > 5 * MINUTE) ok = false;
  if (moving && now - moving.at > 30 * SECOND) ok = false;
  const rates = applyLiveUpdates(saved?.value ?? [], moving?.value ?? []);
  return { at: now, ok, rates: rates.map(publicRate).filter((r): r is BoardRate => r !== null) };
}

const orNull = <T,>(promise: Promise<{ value: T; at: number }>) => promise.then((r) => r.value).catch(() => null);

export async function getSite(): Promise<SiteData> {
  const [prices, days, grtRates, estimate, stories] = await Promise.all([getLive(), orNull(daily()), orNull(grt()), orNull(next()), orNull(news())]);
  const rows = grtRows(grtRates ?? []);
  return {
    ...prices,
    daily: { rate_22k: days?.MJDTA_GOLD_22K ?? [], rate_silver: days?.MJDTA_SILVER ?? [] },
    grt: rows.length > 0 ? { rows, checkedAt: Math.max(...(grtRates ?? []).map((r) => parseTime(r.observed_at) ?? 0)) } : null,
    next: estimate && {
      status: estimate.status,
      training_rows: estimate.training_rows,
      required_rows: estimate.required_rows,
      current_rate: estimate.current_rate,
      world_price_at: estimate.world_price_at,
      estimate: estimate.estimate,
      likely_low: estimate.likely_low,
      likely_high: estimate.likely_high,
      all_tests: estimate.all_tests,
      news_tests: estimate.news_test?.tests ?? null,
      uses_news: estimate.uses_news,
      world_change_pct: estimate.world_change_pct ?? null,
      days: estimate.days ?? [],
    },
    news: stories && {
      scanned: stories.total_fresh_scanned,
      collectedAt: stories.last_collected_at,
      stories: stories.representative_articles
        .filter((s) => s.directional_implication === "BULLISH" || s.directional_implication === "BEARISH")
        .map(({ title, url, source, published_at, directional_implication }) => ({ title, url, source, published_at, directional_implication })),
    },
  };
}
