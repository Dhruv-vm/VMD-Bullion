import { type BoardRate, type NewsStory, applyLiveUpdates, believable, findRate, lastMoved } from "../rate-board";
import type { LiveData, SiteData } from "../site";
import { cached, remember } from "./cache";
import { TROY_OUNCE_GRAMS, estimateNow } from "./estimate";
import { type Feed, readFeed } from "./live-feed";
import { secondsBetweenChecks } from "./pace";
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
  remember("snapshot", snapshot);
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
/** When the rates in use were saved. */
export const ratesSavedAt = async (): Promise<number> => (await orNull(snapshot()))?.value.at ?? 0;
const feed = () => cached("feed", 5 * SECOND, readFeed);
const orNull = <T,>(promise: Promise<{ value: T; at: number }>) => promise.catch(() => null);

const movedAtOf = (saved: Snapshot | null, live: Feed) => lastMoved(live.movedAt, live.rates, saved?.board ?? [], saved?.movedAt);

function together(saved: Snapshot | null, live: { value: Feed; at: number } | null): LiveData {
  const now = Date.now();
  const movedAt = live && movedAtOf(saved, live.value);
  const closed = live?.value.closed ?? false;
  return {
    at: now,
    ok: Boolean(saved && now - saved.at < OVERDUE && live && now - live.at < 90 * SECOND),
    market: live ? { open: !closed && (movedAt === null || now - movedAt < STILL), movedAt } : null,
    rates: applyLiveUpdates<BoardRate>(saved?.board ?? [], believable(live?.value.rates ?? [], saved?.board ?? [])),
    every: secondsBetweenChecks(),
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
  const [gold, dollar, bar] = ["world_gold", "dollar", "bar_1kg"].map((id) => findRate(believable(live?.value.rates ?? [], saved?.board ?? []) as BoardRate[], id)?.latest_price);
  const world: [number, number] | null = live && gold && dollar ? [movedAtOf(saved, live.value) ?? live.at, (gold * dollar) / TROY_OUNCE_GRAMS] : null;
  const liveBar: [number, number] | null = live && bar ? [movedAtOf(saved, live.value) ?? live.at, bar] : null;
  const isRecent = (time: number) => now - time < 24 * HOUR;
  // Headlines come from outside. A link must be an ordinary web address, not code.
  const canShow = (s: NewsStory) => /^https?:\/\//i.test(s.url) && isRecent(Date.parse(s.published_at));
  return {
    ...together(saved, live),
    daily: saved?.daily ?? { rate_22k: [], rate_silver: [] },
    grt: saved?.grt ?? null,
    next: saved && estimateNow(saved.model, world, now, liveBar),
    news: saved && {
      scanned: saved.news.publishedAt.filter(isRecent).length,
      collectedAt: saved.news.collectedAt,
      stories: saved.news.stories.filter((s) => canShow(s)),
      // A copy saved before these were added has none
      silver: (saved.news.silver ?? []).filter((s) => canShow(s)),
      other: (saved.news.other ?? []).filter((s) => canShow(s)),
    },
  };
}
