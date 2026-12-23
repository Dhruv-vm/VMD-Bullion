import { type BoardRate, applyLiveUpdates, believable, findRate } from "../rate-board";
import type { LiveData, SiteData } from "../site";
import { cached } from "./cache";
import { TROY_OUNCE_GRAMS, estimateNow } from "./estimate";
import { type Feed, readFeed } from "./live-feed";
import { host } from "./runtime";
import { type Snapshot, buildSnapshot } from "./snapshot";

/* Puts the saved copy and the live prices together. Runs on the server only. */

const SECOND = 1000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const KEY = "snapshot";
/** The longest gap between two saved copies is overnight, about 12 hours. Older than this means the timer has failed. */
const OVERDUE = 14 * HOUR;
/** Prices that have not moved for this long mean the market is shut, whatever the supplier's own sign says. */
const STILL = 30 * MINUTE;

/** Makes a new copy and stores it. The timer in worker/index.ts calls this. */
export async function saveSnapshot(): Promise<Snapshot> {
  const snapshot = await buildSnapshot();
  await host().RATES?.put(KEY, JSON.stringify(snapshot));
  return snapshot;
}

async function readSnapshot(): Promise<Snapshot> {
  const saved = (await host().RATES?.get(KEY, { type: "json", cacheTtl: 60 })) as Snapshot | null | undefined;
  if (saved && Date.now() - saved.at < OVERDUE) return saved;
  try {
    return await saveSnapshot();
  } catch (error) {
    if (saved) return saved;
    throw error;
  }
}

const snapshot = () => cached("snapshot", MINUTE, readSnapshot);
const feed = () => cached("feed", 3 * SECOND, readFeed);
const orNull = <T,>(promise: Promise<{ value: T; at: number }>) => promise.catch(() => null);

function together(saved: Snapshot | null, live: { value: Feed; at: number } | null): LiveData {
  const now = Date.now();
  const { movedAt = null, closed = false } = live?.value ?? {};
  return {
    at: now,
    ok: Boolean(saved && now - saved.at < OVERDUE && live && now - live.at < 30 * SECOND),
    market: live ? { open: !closed && (movedAt === null || now - movedAt < STILL), movedAt } : null,
    rates: applyLiveUpdates<BoardRate>(saved?.board ?? [], believable(live?.value.rates ?? [], saved?.board ?? [])),
  };
}

export async function getLive(): Promise<LiveData> {
  const [saved, live] = await Promise.all([orNull(snapshot()), orNull(feed())]);
  return together(saved?.value ?? null, live);
}

export async function getSite(): Promise<SiteData> {
  const [found, live] = await Promise.all([orNull(snapshot()), orNull(feed())]);
  const saved = found?.value ?? null;
  const now = Date.now();
  const [gold, dollar] = ["world_gold", "dollar"].map((id) => findRate(believable(live?.value.rates ?? [], saved?.board ?? []) as BoardRate[], id)?.latest_price);
  const world: [number, number] | null = live && gold && dollar ? [live.value.movedAt ?? live.at, (gold * dollar) / TROY_OUNCE_GRAMS] : null;
  const isRecent = (time: number) => now - time < 24 * HOUR;
  return {
    ...together(saved, live),
    daily: saved?.daily ?? { rate_22k: [], rate_silver: [] },
    grt: saved?.grt ?? null,
    next: saved && estimateNow(saved.model, world, now),
    news: saved && {
      scanned: saved.news.publishedAt.filter(isRecent).length,
      collectedAt: saved.news.collectedAt,
      stories: saved.news.stories.filter((s) => isRecent(Date.parse(s.published_at))),
    },
  };
}
