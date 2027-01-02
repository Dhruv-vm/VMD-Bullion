import type { NextRate } from "../site";

/*
 * The experimental estimate of the next 22K rate. The same method as backend/app/services/prediction/next_rate_model.py,
 * which explains it and what was tried and left out. `train` does the heavy part when the saved copy is made;
 * `estimateNow` puts in the current prices for each visitor.
 *
 * Only here, since 27 December 2026: half of the guess comes from the Indian price of a 1 kg gold bar, which already has the
 * duty and the local demand in it. On the 18 rates that could be tested it missed by 57 rupees against 67 with the world price
 * alone. That is still within luck, so it is measured again after every rate and used only while it helps.
 *
 * Since 30 December 2026 the day's news has a small say too. It can move the guess by at most NEWS_SAY, about 23 rupees on a
 * rate of 11,500, and prices do the rest. Over 47 rates that missed by 78.9 rupees against 79.1 without it, so it neither
 * helps nor harms in a way that could be told from luck. A say learned from the past, or a bigger one, missed by 80 to 82.
 */

/** [time in ms, value], oldest first. */
export type Series = Array<[number, number]>;
/** [time first seen in ms, 1 = could push gold up, -1 = down, 0 = unclear], oldest first. */
export type Stories = Array<[number, number]>;

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const MIN_ROWS = 50;
const FIRST_TEST_ROW = 25;
const GAP_WINDOW = 5;
const RIDGE_ALPHA = 5;
const MAX_BETWEEN_RATES = 96 * HOUR;
const MAX_PRICE_AGE = 48 * HOUR;
const CUTOFF = 30 * MINUTE;
/** The most the news can move the guess, as a share of the rate. */
const NEWS_SAY = 0.002;
/** Added to the number of stories, so that one or two alone say little. */
const NEWS_CALM = 2;
const DAYS_SHOWN = 7;
/** Past rates used to see how far Chennai's rate usually is from the bar price. */
const BAR_WINDOW = 5;
const MAX_BAR_AGE = 36 * HOUR;
const MIN_BAR_TESTS = 15;
const MAX_AGE_AT_PUBLICATION = 3 * HOUR;
/** A past rate counts half as much when its world price was this old. Infinity counts every rate the same, as before 24 December 2026. */
const HALF_TRUST_AGE = 12 * HOUR;
export const TROY_OUNCE_GRAMS = 31.1034768;

interface Row {
  rate: number;
  next: number;
  drift: number;
  cutoff: number;
  /** How old the world price was at the cutoff, in ms. */
  age: number;
  /** The log change the bar price points to, or null when it isn't known. */
  bar: number | null;
}

/** Expected log change = base + drift x byDrift. */
interface Fit {
  base: number;
  byDrift: number;
  /** Always 0. Versions before 30 December 2026 multiply by it, so going back to one of them needs it in the saved copy. */
  byNews: 0;
}

export interface Model {
  trainingRows: number;
  rate: number | null;
  /** The world price in rupees when the current rate came out, if one from about that time is known. */
  priceAtRate: number | null;
  /** The last saved world price, used when there is no live one. */
  lastPrice: [number, number] | null;
  usualGap: number | null;
  fit: Fit | null;
  margin: number;
  /** How far the day's news leans, from -1 to 1, or null when there was none. */
  newsLean?: number | null;
  tests: NextRate["all_tests"];
  days: NextRate["days"];
  /** Log of the current rate over the bar price, as usual lately. Null while the bar isn't used. Older copies have none. */
  barGap?: number | null;
  lastBar?: [number, number] | null;
}

const mean = (values: number[]) => values.reduce((a, b) => a + b, 0) / values.length;
const indianDay = (time: number) => new Date(time + 5.5 * HOUR).toISOString().slice(0, 10);

/** Where `time` falls in the series: the index of the last entry at or before it, or -1. */
function lastBefore(series: Series, time: number): number {
  let [low, high] = [0, series.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if (series[middle][0] <= time) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

/** Ridge regression on standardised inputs. Rows with an old world price count for less. */
export function fitRidge(rows: Array<{ x: number; y: number; age: number }>): Fit {
  const n = rows.length;
  const trust = rows.map((r) => 1 / (1 + r.age / HALF_TRUST_AGE));
  const share = n / trust.reduce((a, b) => a + b, 0);
  const weights = trust.map((t) => t * share); // They add up to n, so the ridge is as strong as without them
  const average = (value: (r: (typeof rows)[number]) => number) => rows.reduce((sum, r, i) => sum + weights[i] * value(r), 0) / n;
  const [mx, my] = [average((r) => r.x), average((r) => r.y)];
  let [vx, xy] = [0, 0];
  rows.forEach(({ x, y }, i) => {
    vx += weights[i] * (x - mx) ** 2;
    xy += weights[i] * (x - mx) * (y - my);
  });
  const sx = Math.sqrt(vx / n) || 1;
  const byDrift = xy / sx / (vx / sx / sx + RIDGE_ALPHA) / sx;
  return { base: my - mx * byDrift, byDrift, byNews: 0 };
}

const change = (fit: Fit, drift: number) => fit.base + fit.byDrift * drift;
const push = (lean: number | null | undefined) => (lean ?? 0) * NEWS_SAY;
/** Half from the world price and half from the bar price, when that is known. */
const half = (world: number, bar: number | null) => (bar === null ? world : (world + bar) / 2);
const miss = (row: Row, predicted: number) => Math.abs(row.rate * Math.exp(predicted) - row.next);
const asInput = (row: Row) => ({ x: row.drift, y: Math.log(row.next / row.rate), age: row.age });

/** The stories seen from `from` up to and including `to`. */
const between = (stories: Stories, from: number, to: number) => stories.slice(lastBefore(stories, from - 1) + 1, lastBefore(stories, to) + 1);

/** From near -1 (many stories, all of which could push gold down) to near 1 (all up), or null when no news was collected in the day before. */
export function newsLean(stories: Stories, moment: number): number | null {
  const recent = between(stories, moment - 24 * HOUR, moment);
  if (recent.length === 0) return null;
  const [up, down] = [recent.filter(([, i]) => i > 0).length, recent.filter(([, i]) => i < 0).length];
  return (up - down) / (up + down + NEWS_CALM);
}

const median = (values: number[]) => quantile(values, 0.5);
const recentPrice = (series: Series, time: number, maxAge: number) => {
  const at = lastBefore(series, time);
  return at >= 0 && time - series[at][0] <= maxAge ? series[at][1] : null;
};

function buildRows(rates: Series, prices: Series, bars: Series): { rows: Row[]; usualGap: number | null; barGap: number | null } {
  const barGaps: number[] = [];
  const usualBarGap = () => (barGaps.length >= BAR_WINDOW ? median(barGaps.slice(-BAR_WINDOW)) : null);
  const learnBar = ([published, rate]: [number, number]) => {
    const bar = recentPrice(bars, published - CUTOFF, MAX_BAR_AGE);
    if (bar !== null) barGaps.push(Math.log(rate / bar));
  };
  const gaps: number[] = [];
  const rows: Row[] = [];
  const usual = () => (gaps.length >= GAP_WINDOW ? mean(gaps.slice(-GAP_WINDOW)) : null);
  for (let i = 0; i < rates.length - 1; i++) {
    const [[published, rate], [nextAt, next]] = [rates[i], rates[i + 1]];
    const cutoff = nextAt - CUTOFF;
    learnBar(rates[i]);
    const [bar, barGap] = [recentPrice(bars, cutoff, MAX_BAR_AGE), usualBarGap()];
    const at = lastBefore(prices, cutoff);
    if (at < 0 || cutoff - prices[at][0] > MAX_PRICE_AGE) continue;
    const gap = Math.log(rate / prices[at][1]);
    const before = usual();
    gaps.push(gap);
    if (before !== null && nextAt - published <= MAX_BETWEEN_RATES) rows.push({ rate, next, drift: gap - before, cutoff, age: cutoff - prices[at][0], bar: bar !== null && barGap !== null ? Math.log(bar / rate) + barGap : null });
  }
  const last = rates.at(-1);
  if (last) learnBar(last);
  return { rows, usualGap: usual(), barGap: usualBarGap() };
}

/** Like numpy's quantile: a straight line between the two nearest values. */
function quantile(values: number[], q: number): number {
  const sorted = [...values].sort((a, b) => a - b);
  const at = (sorted.length - 1) * q;
  const low = Math.floor(at);
  return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (at - low);
}

export function train(rates: Series, prices: Series, stories: Stories, now: number, bars: Series = []): Model {
  const { rows, usualGap, barGap } = buildRows(rates, prices, bars);
  const last = rates.at(-1);
  const model: Model = {
    trainingRows: rows.length, rate: last?.[1] ?? null, priceAtRate: null, lastPrice: prices.at(-1) ?? null, usualGap,
    fit: null, margin: 0, newsLean: null, tests: null, days: [], barGap: null, lastBar: bars.at(-1) ?? null,
  };
  if (last) {
    const at = lastBefore(prices, last[0]);
    if (at >= 0 && last[0] - prices[at][0] <= MAX_AGE_AT_PUBLICATION) model.priceAtRate = prices[at][1];
  }
  if (rows.length < MIN_ROWS || !last) return model;

  // Each past rate is predicted only from the rows before it
  const worldOnly = rows.slice(FIRST_TEST_ROW).map((row, i) => ({
    row, predicted: change(fitRidge(rows.slice(0, FIRST_TEST_ROW + i).map(asInput)), row.drift),
  }));
  const withBar = worldOnly.map(({ row, predicted }) => ({ row, predicted: half(predicted, row.bar) }));
  const compared = worldOnly.flatMap((t, i) => (t.row.bar === null ? [] : [miss(t.row, t.predicted) - miss(t.row, withBar[i].predicted)]));
  const usesBar = barGap !== null && compared.length >= MIN_BAR_TESTS && mean(compared) > 0;
  if (usesBar) model.barGap = barGap;
  const tests = (usesBar ? withBar : worldOnly).map(({ row, predicted }) => ({ row, predicted: predicted + push(newsLean(stories, row.cutoff)) }));
  const misses = tests.map((t) => miss(t.row, t.predicted));
  const moved = tests.filter((t) => t.row.next !== t.row.rate);
  model.tests = {
    tests: tests.length,
    average_error: mean(misses),
    average_error_if_unchanged: mean(tests.map((t) => Math.abs(t.row.rate - t.row.next))),
    direction_right: moved.filter((t) => t.predicted > 0 === t.row.next > t.row.rate).length,
    direction_tests: moved.length,
  };
  model.margin = quantile(misses, 0.8);

  model.newsLean = newsLean(stories, now);
  model.fit = fitRidge(rows.map(asInput));

  const byDay = new Map(rates.map(([time, rate]) => [indianDay(time), rate]));
  const estimates = new Map(tests.map((t) => [indianDay(t.row.cutoff + CUTOFF), Math.round(t.row.rate * Math.exp(t.predicted))]));
  const days = [...byDay.keys()].sort();
  for (let i = days.length - 1; i > Math.max(days.length - 1 - DAYS_SHOWN, 0); i--) {
    const start = Date.parse(`${days[i]}T00:00:00+05:30`);
    const seen = between(stories, start, start + 24 * HOUR - 1);
    const rate = byDay.get(days[i])!;
    model.days.push({
      date: days[i],
      rate,
      change: rate - byDay.get(days[i - 1])!,
      estimate: estimates.get(days[i]) ?? null,
      news_up: seen.length ? seen.filter(([, impact]) => impact > 0).length : null,
      news_down: seen.length ? seen.filter(([, impact]) => impact < 0).length : null,
    });
  }
  return model;
}

/** Puts the current world price and bar price, in rupees per gram, into the saved model. */
export function estimateNow(model: Model, live: [number, number] | null, now: number, liveBar: [number, number] | null = null): NextRate {
  const price = live ?? model.lastPrice;
  const result: NextRate = {
    status: "COLLECTING",
    training_rows: model.trainingRows,
    required_rows: MIN_ROWS,
    current_rate: model.rate,
    world_price_at: price && new Date(price[0]).toISOString(),
    estimate: null, likely_low: null, likely_high: null,
    all_tests: model.tests, news_push: null, news_limit: model.rate && Math.round(model.rate * NEWS_SAY),
    world_change_pct: null, days: model.days,
  };
  // No rate comes out on a Sunday, so there is nothing to guess
  if (new Date(now + 5.5 * HOUR).getUTCDay() === 0) return { ...result, status: "SUNDAY" };
  if (!model.fit || !model.rate || model.usualGap === null) return result;
  if (!price || now - price[0] > MAX_PRICE_AGE) return { ...result, status: "WORLD_PRICE_TOO_OLD" };
  const drift = Math.log(model.rate / price[1]) - model.usualGap;
  const bar = liveBar ?? model.lastBar ?? null;
  const byBar = bar && typeof model.barGap === "number" && now - bar[0] <= MAX_PRICE_AGE ? Math.log(bar[1] / model.rate) + model.barGap : null;
  const estimate = model.rate * Math.exp(half(change(model.fit, drift), byBar) + push(model.newsLean));
  return {
    ...result,
    status: "EXPERIMENTAL",
    estimate: Math.round(estimate),
    news_push: typeof model.newsLean === "number" ? Math.round(model.rate * push(model.newsLean)) : null,
    likely_low: Math.round(estimate - model.margin),
    likely_high: Math.round(estimate + model.margin),
    world_change_pct: model.priceAtRate && Number(((price[1] / model.priceAtRate - 1) * 100).toFixed(2)),
  };
}
