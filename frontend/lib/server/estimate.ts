import type { NextRate } from "../site";

/*
 * The experimental estimate of the next 22K rate. The same method as backend/app/services/prediction/next_rate_model.py,
 * which explains it and what was tried and left out. `train` does the heavy part when the saved copy is made;
 * `estimateNow` puts in the current world price for each visitor.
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
const FIRST_NEWS_TEST_ROW = 15;
const MIN_NEWS_TESTS = 30;
const DAYS_SHOWN = 7;
const MAX_AGE_AT_PUBLICATION = 3 * HOUR;
export const TROY_OUNCE_GRAMS = 31.1034768;

interface Row {
  rate: number;
  next: number;
  drift: number;
  cutoff: number;
}

/** Expected log change = base + drift x byDrift + news x byNews. */
interface Fit {
  base: number;
  byDrift: number;
  byNews: number;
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
  newsBalance: number | null;
  tests: NextRate["all_tests"];
  newsTests: number | null;
  usesNews: boolean;
  days: NextRate["days"];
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

/** Ridge regression on standardised inputs. */
function fitRidge(rows: Array<{ x: number; news: number; y: number }>, withNews: boolean): Fit {
  const n = rows.length;
  const [mx, mn, my] = [mean(rows.map((r) => r.x)), mean(rows.map((r) => r.news)), mean(rows.map((r) => r.y))];
  let [vx, vn, xn, xy, ny] = [0, 0, 0, 0, 0];
  for (const { x, news, y } of rows) {
    const [a, b, c] = [x - mx, news - mn, y - my];
    vx += a * a; vn += b * b; xn += a * b; xy += a * c; ny += b * c;
  }
  const sx = Math.sqrt(vx / n) || 1;
  if (!withNews) {
    const byDrift = xy / sx / (vx / sx / sx + RIDGE_ALPHA) / sx;
    return { base: my - mx * byDrift, byDrift, byNews: 0 };
  }
  const sn = Math.sqrt(vn / n) || 1;
  const [a, b, d] = [vx / sx / sx + RIDGE_ALPHA, xn / sx / sn, vn / sn / sn + RIDGE_ALPHA];
  const [e, f] = [xy / sx, ny / sn];
  const det = a * d - b * b;
  const [byDrift, byNews] = [(d * e - b * f) / det / sx, (a * f - b * e) / det / sn];
  return { base: my - mx * byDrift - mn * byNews, byDrift, byNews };
}

const change = (fit: Fit, drift: number, news = 0) => fit.base + fit.byDrift * drift + fit.byNews * news;
const miss = (row: Row, predicted: number) => Math.abs(row.rate * Math.exp(predicted) - row.next);
const asInput = (row: Row, news = 0) => ({ x: row.drift, news, y: Math.log(row.next / row.rate) });

/** The stories seen from `from` up to and including `to`. */
const between = (stories: Stories, from: number, to: number) => stories.slice(lastBefore(stories, from - 1) + 1, lastBefore(stories, to) + 1);

/** From -1 (every story could push gold down) to 1 (all up), or null when no news was collected in the day before. */
export function newsBalance(stories: Stories, moment: number): number | null {
  const recent = between(stories, moment - 24 * HOUR, moment);
  if (recent.length === 0) return null;
  const [up, down] = [recent.filter(([, i]) => i > 0).length, recent.filter(([, i]) => i < 0).length];
  return up + down > 0 ? (up - down) / (up + down) : 0;
}

function buildRows(rates: Series, prices: Series): { rows: Row[]; usualGap: number | null } {
  const gaps: number[] = [];
  const rows: Row[] = [];
  const usual = () => (gaps.length >= GAP_WINDOW ? mean(gaps.slice(-GAP_WINDOW)) : null);
  for (let i = 0; i < rates.length - 1; i++) {
    const [[published, rate], [nextAt, next]] = [rates[i], rates[i + 1]];
    const cutoff = nextAt - CUTOFF;
    const at = lastBefore(prices, cutoff);
    if (at < 0 || cutoff - prices[at][0] > MAX_PRICE_AGE) continue;
    const gap = Math.log(rate / prices[at][1]);
    const before = usual();
    gaps.push(gap);
    if (before !== null && nextAt - published <= MAX_BETWEEN_RATES) rows.push({ rate, next, drift: gap - before, cutoff });
  }
  return { rows, usualGap: usual() };
}

/** Like numpy's quantile: a straight line between the two nearest values. */
function quantile(values: number[], q: number): number {
  const sorted = [...values].sort((a, b) => a - b);
  const at = (sorted.length - 1) * q;
  const low = Math.floor(at);
  return sorted[low] + (sorted[Math.min(low + 1, sorted.length - 1)] - sorted[low]) * (at - low);
}

/** The same model with and without news on the same rates. News helps if its gain is over twice its standard error. */
function testNews(rows: Row[], stories: Stories) {
  const covered = rows.flatMap((row) => {
    const news = newsBalance(stories, row.cutoff);
    return news === null ? [] : [{ row, news }];
  });
  if (covered.length - FIRST_NEWS_TEST_ROW < 2) return { tests: null, helps: false, covered };
  const gains = covered.slice(FIRST_NEWS_TEST_ROW).map(({ row, news }, i) => {
    const known = covered.slice(0, FIRST_NEWS_TEST_ROW + i).map((c) => asInput(c.row, c.news));
    return miss(row, change(fitRidge(known, false), row.drift)) - miss(row, change(fitRidge(known, true), row.drift, news));
  });
  const gain = mean(gains);
  const spread = Math.sqrt(gains.reduce((sum, g) => sum + (g - gain) ** 2, 0) / (gains.length - 1));
  return { tests: gains.length, helps: gains.length >= MIN_NEWS_TESTS && gain > (2 * spread) / Math.sqrt(gains.length), covered };
}

export function train(rates: Series, prices: Series, stories: Stories, now: number): Model {
  const { rows, usualGap } = buildRows(rates, prices);
  const last = rates.at(-1);
  const model: Model = {
    trainingRows: rows.length, rate: last?.[1] ?? null, priceAtRate: null, lastPrice: prices.at(-1) ?? null, usualGap,
    fit: null, margin: 0, newsBalance: null, tests: null, newsTests: null, usesNews: false, days: [],
  };
  if (last) {
    const at = lastBefore(prices, last[0]);
    if (at >= 0 && last[0] - prices[at][0] <= MAX_AGE_AT_PUBLICATION) model.priceAtRate = prices[at][1];
  }
  if (rows.length < MIN_ROWS || !last) return model;

  // Each past rate is predicted only from the rows before it
  const tests = rows.slice(FIRST_TEST_ROW).map((row, i) => ({
    row, predicted: change(fitRidge(rows.slice(0, FIRST_TEST_ROW + i).map((r) => asInput(r)), false), row.drift),
  }));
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

  const news = testNews(rows, stories);
  model.newsTests = news.tests;
  model.newsBalance = newsBalance(stories, now);
  model.usesNews = news.helps && model.newsBalance !== null;
  model.fit = model.usesNews ? fitRidge(news.covered.map((c) => asInput(c.row, c.news)), true) : fitRidge(rows.map((r) => asInput(r)), false);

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

/** Puts the current world price, in rupees per gram, into the saved model. */
export function estimateNow(model: Model, live: [number, number] | null, now: number): NextRate {
  const price = live ?? model.lastPrice;
  const result: NextRate = {
    status: "COLLECTING",
    training_rows: model.trainingRows,
    required_rows: MIN_ROWS,
    current_rate: model.rate,
    world_price_at: price && new Date(price[0]).toISOString(),
    estimate: null, likely_low: null, likely_high: null,
    all_tests: model.tests, news_tests: model.newsTests, uses_news: model.usesNews,
    world_change_pct: null, days: model.days,
  };
  if (!model.fit || !model.rate || model.usualGap === null) return result;
  if (!price || now - price[0] > MAX_PRICE_AGE) return { ...result, status: "WORLD_PRICE_TOO_OLD" };
  const drift = Math.log(model.rate / price[1]) - model.usualGap;
  const estimate = model.rate * Math.exp(change(model.fit, drift, model.newsBalance ?? 0));
  return {
    ...result,
    status: "EXPERIMENTAL",
    estimate: Math.round(estimate),
    likely_low: Math.round(estimate - model.margin),
    likely_high: Math.round(estimate + model.margin),
    world_change_pct: model.priceAtRate && Number(((price[1] / model.priceAtRate - 1) * 100).toFixed(2)),
  };
}
