import type { LiveUpdate } from "../rate-board";
import { setting } from "./runtime.ts";

/* Reads the supplier's live price file. The rules match backend/app/services/kjpl/city_parser.py and validator.py. */

const FEED = "http://www.kjpl.in/client/kjpl.txt";
const AGENT = "Mozilla/5.0 (compatible; VMDBullion/1.0)";

export interface Feed {
  /** When the supplier last changed the file, or null when it doesn't say. */
  movedAt: number | null;
  /** The supplier's own "market closed" sign. */
  closed: boolean;
  rates: LiveUpdate[];
}

/** Supplier's number -> city and product. */
const BARS: Record<string, [string, string]> = {
  "47": ["ALL_INDIA", "bar_1kg"],
  "48": ["CHENNAI", "bar_100g"],
  "49": ["BENGALURU", "bar_100g"],
  "50": ["MUMBAI", "bar_100g"],
  "51": ["COIMBATORE", "bar_100g"],
  "52": ["HYDERABAD", "bar_100g"],
};
const WORLD: Record<string, string> = {
  G: "world_gold", "SPOT-GOLD": "world_gold",
  S: "world_silver", "SPOT-SILVER": "world_silver",
  I: "dollar", "SPOT-INR": "dollar",
};
/** A price outside these is a mistake in the file and is not shown. */
const LIMITS: Record<string, [number, number]> = {
  bar_1kg: [5_000, 50_000],
  bar_100g: [5_000, 50_000],
  world_gold: [1_000, 10_000],
  world_silver: [15, 200],
  dollar: [60, 150],
  contract_gold: [50_000, 500_000],
  contract_silver: [80_000, 1_500_000],
};

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const CONTRACT = new RegExp(`^(GOLD|SILVER)(${MONTHS.join("|")})?$`);

function number(text: string | undefined): number | null {
  const value = Number.parseFloat((text ?? "").replace(/,/g, ""));
  return Number.isFinite(value) && value > 0 ? value : null;
}

/** "12/23/2026 06:16:53 PM", month first, Indian time. */
export function feedTime(text: string | undefined): number | null {
  const m = /^"?\s*(\d{1,2})\/(\d{1,2})\/(\d{4}) (\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?/i.exec((text ?? "").trim());
  if (!m) return null;
  const [month, day, year, clock, minute, second] = [m[1], m[2], m[3], m[4], m[5], m[6] ?? "0"].map(Number);
  if (month < 1 || month > 12 || day < 1 || day > 31 || clock > 23 || minute > 59) return null;
  const hour = m[7] ? (clock % 12) + (m[7].toUpperCase() === "PM" ? 12 : 0) : clock;
  return Date.UTC(year, month - 1, day, hour, minute, second) - 5.5 * 60 * 60_000;
}

export function parseFeed(text: string, now: number): Feed {
  const lines = text.split(/\r?\n/).map((line) => line.trim().split("\t").map((field) => field.trim())).filter((f) => f.length >= 3);
  const thisMonth = new Date(now + 5.5 * 60 * 60_000).getUTCMonth();
  // The contract's name changes when it rolls over (GOLDDEC, then GOLDFEB). The one ending soonest is the one shown.
  const front: Record<string, { symbol: string; wait: number }> = {};
  for (const [type, symbol] of lines) {
    const match = type === "2" ? CONTRACT.exec(symbol.toUpperCase()) : null;
    if (!match) continue;
    const wait = match[2] ? (MONTHS.indexOf(match[2]) - thisMonth + 12) % 12 : -1;
    if (!front[match[1]] || wait < front[match[1]].wait) front[match[1]] = { symbol: symbol.toUpperCase(), wait };
  }

  const feed: Feed = { movedAt: null, closed: false, rates: [] };
  const seen = new Date(now).toISOString();
  const add = (city: string, id: string, f: string[], range: boolean) => {
    const [buy, sell] = [number(f[3]), number(f[4])];
    const price = sell ?? (range ? buy : null);
    const [low, high] = LIMITS[id];
    if (price === null || price < low || price > high) return;
    const [dayHigh, dayLow] = range ? [number(f[5]), number(f[6])] : [null, null];
    feed.rates.push({
      city_code: city, product_id: id, latest_price: price, buy_price: buy, last_collected_at: seen,
      ...(dayHigh && dayLow ? { day_high: dayHigh, day_low: dayLow } : {}),
    });
  };
  for (const f of lines) {
    const symbol = f[1].toUpperCase();
    if (f[0] === "3" && BARS[f[1]]) add(BARS[f[1]][0], BARS[f[1]][1], f, false);
    else if (f[0] === "1" && WORLD[symbol]) add("ALL_INDIA", WORLD[symbol], f, true);
    else if (f[0] === "2" && symbol === front.GOLD?.symbol) add("ALL_INDIA", "contract_gold", f, true);
    else if (f[0] === "2" && symbol === front.SILVER?.symbol) add("ALL_INDIA", "contract_silver", f, true);
    else if (f[0] === "4") {
      feed.closed = f[4] === "1";
      feed.movedAt = feedTime(f[6]);
    }
  }
  const moved = feed.movedAt === null ? null : new Date(feed.movedAt).toISOString();
  for (const rate of feed.rates) rate.source_published_at = moved;
  return feed;
}

/** The file is about 3 KB. Something far bigger is not it, and could use up the server's memory. */
const MOST_BYTES = 200_000;

export async function smallText(res: Response): Promise<string> {
  const reader = res.body?.getReader();
  if (!reader) return "";
  const decoder = new TextDecoder();
  let [text, size] = ["", 0];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return text + decoder.decode();
    size += value.byteLength;
    if (size > MOST_BYTES) {
      await reader.cancel();
      throw new Error("The live file is far too big");
    }
    text += decoder.decode(value, { stream: true });
  }
}

export async function readFeed(): Promise<Feed> {
  const res = await fetch(setting("LIVE_FEED_URL") ?? FEED, { cache: "no-store", headers: { "User-Agent": AGENT }, signal: AbortSignal.timeout(4_000) });
  if (!res.ok) throw new Error(`Live prices answered ${res.status}`);
  const now = Date.now();
  const feed = parseFeed(await smallText(res), now);
  if (feed.rates.length === 0) throw new Error("The live file had no usable prices");
  if (feed.movedAt !== null && feed.movedAt > now + 60_000) throw new Error("The live file is dated in the future");
  return feed;
}
