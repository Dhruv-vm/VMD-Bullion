import { setting } from "./runtime.ts";

/*
 * How often open pages ask for new prices. Cloudflare's free plan answers 100,000 requests a day for the whole account and
 * then nothing until the next day (5:30 am in India), so the busier the site is, the longer pages wait.
 * LIVE_SECONDS sets one fixed wait instead, for a plan without that limit.
 */

const MINUTE = 60_000;
/** Requests in the last minute, and the seconds to wait up to that many. Counted in each copy of the site by itself. */
const STEPS: Array<[number, number]> = [[40, 10], [90, 20], [160, 40]];
const BUSIEST_SECONDS = 60;

const shared = globalThis as { vmdPace?: { from: number; count: number; before: number } };

export function countRequest(now = Date.now()): void {
  const pace = (shared.vmdPace ??= { from: now, count: 0, before: 0 });
  if (now - pace.from >= MINUTE) {
    pace.before = now - pace.from < 2 * MINUTE ? pace.count : 0;
    pace.from = now;
    pace.count = 0;
  }
  pace.count += 1;
}

export function secondsBetweenChecks(): number {
  const fixed = Number(setting("LIVE_SECONDS"));
  if (fixed >= 5) return fixed;
  const { count, before } = shared.vmdPace ?? { count: 0, before: 0 };
  const busy = Math.max(count, before);
  return STEPS.find(([most]) => busy <= most)?.[1] ?? BUSIEST_SECONDS;
}
