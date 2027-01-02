/*
 * What the site's timer does on each run. The times themselves are in wrangler.jsonc, in UTC. The free plan allows few timers,
 * so one of them runs all day, and this says what each run is for.
 */

/** The hours (UTC) in which new rates or news are collected often: 8:30 to 11:30 am, 1:30 to 7:30 pm and 8:30 to 9:30 pm in India. */
const BUSY = new Set([3, 4, 5, 8, 9, 10, 11, 12, 13, 15]);
/** From 11:30 am to 1:30 pm rates are checked every 15 minutes, and copied two minutes after each check. */
const MIDDAY = new Set([6, 7]);
const AFTER_A_CHECK = new Set([2, 17, 32, 47]);
/** Otherwise only the page is drawn, at most 10 minutes apart. Each time takes 2 of the 1,000 writes a day that are free. */
const DRAWING = new Set([7, 17, 22, 32, 37, 47, 57]);

/** "copy" reads the database and draws the pages, "draw" only draws them, so the database can go on sleeping. */
export function jobAt(ms: number): "copy" | "draw" | "nothing" {
  const time = new Date(ms);
  const hour = time.getUTCHours();
  const minute = time.getUTCMinutes();
  if (BUSY.has(hour) || (MIDDAY.has(hour) && AFTER_A_CHECK.has(minute))) return "copy";
  return DRAWING.has(minute) ? "draw" : "nothing";
}
