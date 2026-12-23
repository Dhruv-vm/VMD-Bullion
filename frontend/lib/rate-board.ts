/** Rows and wording for the live rate board. */

export interface BoardRate {
  product_id: string;
  city_code: string;
  latest_price: number;
  buy_price?: number | null;
  currency?: string;
  source_published_at?: string | null;
  last_collected_at?: string | null;
  /** When this rate was last looked up, even if it had not changed. */
  checked_at?: string | null;
  day_high?: number;
  day_low?: number;
  day_checks?: number;
}

export interface BoardRow {
  key: string;
  title: string;
  unit: string;
  note?: string;
  decimals: number;
  rate?: BoardRate;
}

export interface BoardGroup {
  key: string;
  title: string;
  rows: BoardRow[];
}

const CITIES: Array<[string, string]> = [
  ["CHENNAI", "Chennai"],
  ["BENGALURU", "Bengaluru"],
  ["MUMBAI", "Mumbai"],
  ["COIMBATORE", "Coimbatore"],
  ["HYDERABAD", "Hyderabad"],
];

/** A price from the live feed. Only the fields that change are sent. */
export type LiveUpdate = Pick<BoardRate, "city_code" | "product_id" | "latest_price"> & Partial<BoardRate>;

export type Move = "up" | "down";
/** Which buying and selling prices changed in the last update, by rateKey. */
export type Moves = Record<string, { buy?: Move; sell?: Move }>;

export function rateKey(rate: Pick<BoardRate, "city_code" | "product_id">): string {
  return `${rate.city_code}/${rate.product_id}`;
}

function isOlder(a: LiveUpdate, b: LiveUpdate): boolean {
  const [timeA, timeB] = [parseTime(a.last_collected_at), parseTime(b.last_collected_at)];
  return timeA !== null && timeB !== null && timeA < timeB;
}

/** How far a live price may be from the last saved one, at most 14 hours older, before it is not believed. */
const BELIEVABLE = { metal: 0.12, silver: 0.2 };

/** Leaves out live prices no real market move explains, whether a mistake at the supplier or someone altering the file on its way. */
export function believable(updates: LiveUpdate[], saved: BoardRate[]): LiveUpdate[] {
  const byKey = new Map(saved.map((r) => [rateKey(r), r.latest_price]));
  return updates.filter((u) => {
    const last = byKey.get(rateKey(u));
    return !last || Math.abs(u.latest_price / last - 1) <= (u.product_id.includes("silver") ? BELIEVABLE.silver : BELIEVABLE.metal);
  });
}

/** Put live prices into the full list. Prices older than the ones shown are ignored. */
export function applyLiveUpdates<T extends BoardRate>(rates: T[], updates: LiveUpdate[]): T[] {
  const byKey = new Map(updates.map((u) => [rateKey(u), u]));
  return rates.map((rate) => {
    const update = byKey.get(rateKey(rate));
    if (!update || isOlder(update, rate)) return rate;
    const merged = { ...rate, ...update };
    if (update.day_high === undefined && rate.day_high !== undefined && rate.day_low !== undefined) {
      merged.day_high = Math.max(rate.day_high, update.latest_price);
      merged.day_low = Math.min(rate.day_low, update.latest_price);
    }
    return merged;
  });
}

/** Take a full list from the server, but keep any price already shown that is newer. */
export function applySnapshot<T extends BoardRate>(current: T[], snapshot: T[]): T[] {
  const byKey = new Map(current.map((r) => [rateKey(r), r]));
  return snapshot.map((rate) => {
    const shown = byKey.get(rateKey(rate));
    return shown && isOlder(rate, shown) ? shown : rate;
  });
}

function compare(before: number | null | undefined, after: number | null | undefined): Move | undefined {
  if (!before || !after || before === after) return undefined;
  return after > before ? "up" : "down";
}

export function findMoves(before: BoardRate[], after: BoardRate[]): Moves {
  const old = new Map(before.map((r) => [rateKey(r), r]));
  const moves: Moves = {};
  for (const rate of after) {
    const previous = old.get(rateKey(rate));
    const buy = compare(previous?.buy_price, rate.buy_price);
    const sell = compare(previous?.latest_price, rate.latest_price);
    if (buy || sell) moves[rateKey(rate)] = { buy, sell };
  }
  return moves;
}

export function findRate(rates: BoardRate[], productId: string, cityCode?: string): BoardRate | undefined {
  return rates.find((r) => r.product_id === productId && (!cityCode || r.city_code === cityCode));
}

/** The 100 g bar in each city, or one row when every city has the same price, as it usually does. */
function cityRows(rates: BoardRate[]): BoardRow[] {
  const rows = CITIES.map(([code, name]) => ({
    key: `bar_100g_${code}`,
    title: `100 g bar, 999, ${name}`,
    unit: "₹ per gram, 24K",
    decimals: 2,
    rate: findRate(rates, "bar_100g", code),
  }));
  const [first] = rows;
  if (!first.rate || rows.some((r) => r.rate?.latest_price !== first.rate?.latest_price)) return rows;
  const names = CITIES.map(([, name]) => name);
  return [{ ...first, key: "bar_100g_ALL", title: "100 g bar, 999", note: `Same price in ${names.slice(0, -1).join(", ")} and ${names.at(-1)}` }];
}

export function buildBoardGroups(rates: BoardRate[]): BoardGroup[] {
  const row = (key: string, title: string, unit: string, decimals: number): BoardRow => ({
    key, title, unit, decimals, rate: findRate(rates, key),
  });
  return [
    {
      key: "world",
      title: "World market",
      rows: [
        row("world_gold", "Gold", "$ per ounce", 2),
        row("world_silver", "Silver", "$ per ounce", 2),
        row("dollar", "Dollar", "₹ per $1", 2),
      ],
    },
    {
      key: "contracts",
      title: "Indian contracts",
      rows: [
        row("contract_gold", "Gold", "₹ per 10 g", 0),
        row("contract_silver", "Silver", "₹ per kg", 0),
      ],
    },
    {
      key: "bars",
      title: "Gold bars",
      rows: [
        row("bar_1kg", "1 kg bar, 99.99", "₹ per gram, 24K", 2),
        ...cityRows(rates),
      ],
    },
  ];
}

export function formatPrice(value: number, decimals: number): string {
  return new Intl.NumberFormat("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value);
}

export function parseTime(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const time = Date.parse(/(Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`);
  return Number.isNaN(time) ? null : time;
}

/** Not collected in the day before the newest rate on the board, so it should not be read as today's. */
export function isOutOfDate(rate: BoardRate, newest: number | null): boolean {
  const collected = parseTime(rate.last_collected_at);
  return collected !== null && newest !== null && newest - collected > 24 * 60 * 60 * 1000;
}

export function newestCheck(rates: BoardRate[]): number | null {
  const times = rates.map((r) => parseTime(r.last_collected_at)).filter((t): t is number => t !== null);
  return times.length > 0 ? Math.max(...times) : null;
}

/** Collected in the last 30 seconds: the feed is read every 5. */
export function isLive(newest: number | null, now: number): boolean {
  return newest !== null && now - newest < 30_000;
}

const indianDate = (time: number) => new Date(time).toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

/** "Today", "Yesterday" or "Mon, 21 Dec" for a date like 2026-12-21. */
export function dayName(date: string, now: number): string {
  if (date === indianDate(now)) return "Today";
  if (date === indianDate(now - 24 * 60 * 60 * 1000)) return "Yesterday";
  return new Date(`${date}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short" });
}

export interface DailyRate {
  date: string;
  rate: number;
}

/** The current rate against the last rate of an earlier day. Null until that day is known. */
export function changeSinceDayBefore(rate: BoardRate | undefined, days: DailyRate[]): { amount: number; date: string } | null {
  const published = parseTime(rate?.source_published_at);
  if (!rate || published === null) return null;
  const before = days.find((d) => d.date < indianDate(published));
  return before ? { amount: rate.latest_price - before.rate, date: before.date } : null;
}

export interface WeightRow {
  label: string;
  /** The same weight at the last rate of the day before. */
  before: number | null;
  price: number;
  change: number | null;
  withGst: number | null;
}

/** The per-gram rate worked out for the weights people buy. 8 grams is one sovereign. */
export function weightRows(rate: BoardRate, gst: BoardRate | undefined, change: number | null, weights: Array<[string, number]>): WeightRow[] {
  return weights.map(([label, grams]) => ({
    label,
    before: change === null ? null : (rate.latest_price - change) * grams,
    price: rate.latest_price * grams,
    change: change === null ? null : change * grams,
    withGst: gst ? gst.latest_price * grams : null,
  }));
}

/** One check has no high or low, only a price. A high and low from the market itself come without a count. */
export function dayRange(rate: BoardRate | undefined, decimals: number): { high: string; low: string } | null {
  if (!rate || rate.day_high === undefined || rate.day_low === undefined || (rate.day_checks ?? 2) < 2) return null;
  return { high: formatPrice(rate.day_high, decimals), low: formatPrice(rate.day_low, decimals) };
}

/** Where the price sits between the day's low (0) and high (100). */
export function rangePosition(rate: Pick<BoardRate, "latest_price" | "day_high" | "day_low">): number {
  const { latest_price: price, day_high: high, day_low: low } = rate;
  if (high === undefined || low === undefined || high <= low) return 50;
  return Math.min(100, Math.max(0, ((price - low) / (high - low)) * 100));
}

/** Paise only matter on small amounts. */
export function rupees(value: number): string {
  return `₹${formatPrice(value, value < 1000 && !Number.isInteger(value) ? 2 : 0)}`;
}

/** Node and browsers can put different kinds of space before am and pm, which would make the two pages differ. */
const plainSpaces = (text: string) => text.replace(/[\u00a0\u202f]/g, " ").toLowerCase();

export function clockTime(time: number, timeZone: string): string {
  return plainSpaces(new Date(time).toLocaleTimeString("en-IN", { timeZone, hour: "numeric", minute: "2-digit" }));
}

export function exactTime(time: number): string {
  return plainSpaces(new Date(time).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }));
}

export function dayAndTime(time: number | null, now: number): string {
  if (time === null) return "Unknown";
  const day = (t: number) => new Date(t).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short" });
  const clock = clockTime(time, "Asia/Kolkata");
  return day(time) === day(now) ? `${clock} today` : `${clock}, ${day(time)}`;
}

export interface GrtRate {
  canonical_product_id: string;
  price_per_gram: number;
  observed_at: string;
}

const GRT_PRODUCTS: Array<[string, string]> = [
  ["GRT_GOLD_24K", "Gold 24K"],
  ["GRT_GOLD_22K", "Gold 22K"],
  ["GRT_GOLD_18K", "Gold 18K"],
  ["GRT_GOLD_14K", "Gold 14K"],
  ["GRT_GOLD_9K", "Gold 9K"],
  ["GRT_SILVER", "Silver"],
  ["GRT_PLATINUM", "Platinum"],
];

export function grtRows(rates: GrtRate[]): Array<{ label: string; price: number }> {
  return GRT_PRODUCTS.flatMap(([id, label]) => {
    const rate = rates.find((r) => r.canonical_product_id === id);
    return rate ? [{ label, price: rate.price_per_gram }] : [];
  });
}

export interface NewsStory {
  title: string;
  url: string;
  source: string;
  published_at: string;
  directional_implication: string;
}

export interface NewsSide {
  key: "BULLISH" | "BEARISH";
  title: string;
  stories: NewsStory[];
}

/** Stories that could move gold, newest first, split by direction. Unclear and mixed ones are left out. */
export function newsSides(stories: NewsStory[]): NewsSide[] {
  const side = (key: NewsSide["key"], title: string): NewsSide => ({
    key,
    title,
    stories: stories
      .filter((s) => s.directional_implication === key && /^https?:\/\//i.test(s.url))
      .sort((a, b) => (parseTime(b.published_at) ?? 0) - (parseTime(a.published_at) ?? 0)),
  });
  return [side("BULLISH", "Could push gold up"), side("BEARISH", "Could push gold down")];
}

/** One plain sentence on which way the clear stories point. */
export function newsLean(sides: NewsSide[]): string {
  const [up, down] = sides.map((s) => s.stories.length);
  if (up === down) return `Evenly split: ${up} up and ${down} down.`;
  return `More news points ${up > down ? "up" : "down"}: ${Math.max(up, down)} of the ${up + down} clear ${up + down === 1 ? "story" : "stories"}.`;
}

/** The rate and day to share. The day is when the rate was set, so an old rate never carries today's date. */
export function shareRate(rates: BoardRate[]): { price: string; day: string; date: string } | null {
  const gold = findRate(rates, "rate_22k");
  const published = parseTime(gold?.source_published_at);
  if (!gold || published === null) return null;
  const date = indianDate(published);
  const day = new Date(published).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "long" });
  return { price: rupees(gold.latest_price), day, date };
}

/** The GST in a rate, such as "3%", worked out from the prices before and after it. */
export function gstPercent(net: BoardRate | undefined, gross: BoardRate | undefined): string {
  if (!net || !gross) return "";
  return `${Number(((gross.latest_price / net.latest_price - 1) * 100).toFixed(2))}%`;
}

/** News feeds often repeat the paper's name at the end of the headline. */
export function headline(story: Pick<NewsStory, "title" | "source">): string {
  const ending = ` - ${story.source}`;
  return story.title.endsWith(ending) ? story.title.slice(0, -ending.length) : story.title;
}

/** The rate was as late as 10:09 am in December 2026, and the last morning check is at 10:45. After 11:15, no rate means no rate. */
const MORNING_OVER = 11 * 60 + 15;
const MORNING_CHECK = 10 * 60 + 15;
const indianMinutes = (time: number) => {
  const india = new Date(time + 5.5 * 60 * 60_000);
  return india.getUTCHours() * 60 + india.getUTCMinutes();
};

/**
 * Why the newest rate is not today's. Null when it is.
 * It is only called a holiday when the rate was looked for this morning and nothing new was there. Otherwise the checking failed.
 */
export function whyNoRateToday(published: number, now: number, checked: number | null): "sunday" | "early" | "holiday" | "unchecked" | null {
  if (indianDate(published) === indianDate(now)) return null;
  if (new Date(now + 5.5 * 60 * 60_000).getUTCDay() === 0) return "sunday";
  if (indianMinutes(now) < MORNING_OVER) return "early";
  return checked !== null && indianDate(checked) === indianDate(now) && indianMinutes(checked) >= MORNING_CHECK ? "holiday" : "unchecked";
}

/** Says whose rate is on show and why, such as "Due to a holiday, this is yesterday's rate." Null when it is today's. */
export function oldRateNote(published: number, now: number, checked: number | null): string | null {
  const why = whyNoRateToday(published, now, checked);
  if (why === null) return null;
  const show = (options: Intl.DateTimeFormatOptions) => new Date(published).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", ...options });
  const day = 24 * 60 * 60_000;
  const rate =
    why !== "sunday" && indianDate(published) === indianDate(now - day) ? "yesterday’s rate"
    : now - published < 6 * day ? `${show({ weekday: "long" })}’s rate`
    : `the rate from ${show({ day: "numeric", month: "long" })}`;
  return {
    sunday: `The market is closed on Sundays, so this is ${rate}. The next one is due on Monday morning.`,
    early: `Today’s rate isn’t out yet, so this is ${rate}. The new one usually comes by about 10:15 am.`,
    holiday: `Due to a holiday, this is ${rate}. If a new one comes, it shows here by itself.`,
    unchecked: `We couldn’t check today’s rate yet, so this is ${rate}. The new one shows here by itself.`,
  }[why];
}
