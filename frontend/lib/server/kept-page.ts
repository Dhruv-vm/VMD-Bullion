import type { Metal } from "../rate-board";
import { host } from "./runtime.ts";

/*
 * The finished page, kept in Cloudflare KV. Drawing it takes about 20 times more computing than the free plan allows for one
 * request, and every copy of the Worker would have to do it once. So the timer draws it, and a new copy of the Worker reads it.
 * Only the timer writes: the free plan allows 1,000 writes a day for the whole account, and the rates need theirs.
 */

export interface KeptPage {
  at: number;
  /** When the rates in it were saved */
  ratesAt: number;
  headers: [string, string][];
  html: string;
}

/** The timer draws a page at least every 10 minutes (lib/timer.ts). An older one is not used. */
export const KEPT_MS = 11 * 60_000;

/** Each version of the site keeps its own page, since an old page asks for files that a new version no longer has. */
function keyOf(metal: Metal): string | null {
  const version = (host().VERSION as { id?: string } | undefined)?.id;
  return version ? `page:${version}:${metal}` : null;
}

export async function keepPage(metal: Metal, page: KeptPage): Promise<void> {
  const key = keyOf(metal);
  if (key) await host().RATES?.put(key, JSON.stringify(page), { expirationTtl: 3600 });
}

/** The page says "today" and "yesterday", so one from before midnight in India is not used after it. */
const dayOf = (ms: number): number => Math.floor((ms + 5.5 * 3_600_000) / 86_400_000);

/** The kept page, or null when it is missing, too old, from the day before, or has older rates than the ones saved now. */
export async function keptPage(metal: Metal, ratesAt: number, now = Date.now()): Promise<KeptPage | null> {
  const key = keyOf(metal);
  if (!key) return null;
  const page = (await host().RATES?.get(key, { type: "json", cacheTtl: 60 }).catch(() => null)) as KeptPage | null | undefined;
  return page && now - page.at < KEPT_MS && dayOf(page.at) === dayOf(now) && page.ratesAt >= ratesAt ? page : null;
}
