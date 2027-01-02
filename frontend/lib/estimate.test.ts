import assert from "node:assert/strict";
import { test } from "node:test";
import { type Series, type Stories, estimateNow, fitRidge, newsLean, train } from "./server/estimate.ts";

const DAY = 24 * 60 * 60_000;
const START = Date.parse("2026-09-01T10:00:00+05:30");

/** Made-up past in which each rate closes half of the last gap to a world price that swings up and down. */
function past(count: number): { rates: Series; prices: Series } {
  const [rates, prices]: [Series, Series] = [[], []];
  let rate = 11_500;
  for (let i = 0; i < count; i++) {
    const world = 10_800 + 200 * Math.sin(i / 2);
    prices.push([START + i * DAY - 2 * 60 * 60_000, world]);
    rate += (world * 1.065 - rate) / 2;
    rates.push([START + i * DAY, Math.round(rate)]);
  }
  return { rates, prices };
}

test("waits until there are enough past rates", () => {
  const { rates, prices } = past(30);
  const model = train(rates, prices, [], START + 30 * DAY);
  assert.equal(estimateNow(model, null, START + 30 * DAY).status, "COLLECTING");
});

test("follows the world price, and gives no number when that price is too old", () => {
  const { rates, prices } = past(80);
  const now = rates.at(-1)![0] + 60_000;
  const model = train(rates, prices, [], now);
  const [low, high] = [10_500, 11_300].map((world) => estimateNow(model, [now, world], now));
  assert.equal(low.status, "EXPERIMENTAL");
  assert.ok(low.estimate! < high.estimate!);
  assert.ok(low.likely_low! < low.estimate! && low.estimate! < low.likely_high!);
  assert.equal(low.days.length, 7);
  const later = estimateNow(model, null, now + 4 * DAY);
  assert.equal(later.status, "WORLD_PRICE_TOO_OLD");
  assert.equal(later.estimate, null);
});

test("a past rate with an old world price counts for less, as in the Python version", () => {
  const HOUR = 60 * 60_000;
  const rows = [[0.01, -0.01, 1], [-0.02, 0.015, 3], [0.005, -0.002, 12], [0.03, 0.02, 40], [-0.004, 0.001, 0]].map(([x, y, hours]) => ({ x, y, age: hours * HOUR }));
  const fit = fitRidge(rows);
  assert.ok(Math.abs(fit.base - 0.002077944599) < 1e-9 && Math.abs(fit.byDrift - -0.1543021422) < 1e-9);
  // The day with the 40 hour old price pulls the line up, and pulls less than it would with a fresh one
  assert.ok(fit.byDrift < fitRidge(rows.map((r) => ({ ...r, age: 0 }))).byDrift);
});

test("the bar price is half of the guess while it makes past guesses closer, and left out when it doesn't", () => {
  const { rates, prices } = past(80);
  const now = rates.at(-1)![0] + 60_000;
  // A bar price that already knows the next rate, and one that says nothing useful
  const good: Series = rates.slice(1).map(([time, rate]) => [time - 60 * 60_000, rate * 1.1]);
  const useless: Series = rates.slice(1).map(([time], i) => [time - 60 * 60_000, 12_600 * (i % 2 ? 1.05 : 0.95)]);
  const [alone, helped, ignored] = [[], good, useless].map((bars) => train(rates, prices, [], now, bars));
  assert.ok(helped.tests!.average_error < alone.tests!.average_error);
  assert.equal(ignored.barGap, null);
  assert.deepEqual(ignored.tests, alone.tests);
  const guess = (bar: number) => estimateNow(helped, [now, 10_800], now, [now, bar]).estimate!;
  assert.ok(guess(12_900) > guess(12_700));
  // A copy saved before the bar was used still gives a guess
  const { barGap, lastBar, ...older } = alone;
  assert.ok(barGap === null && lastBar === null && estimateNow(older, [now, 10_800], now).estimate! > 0);
});

test("there is no guess on a Sunday in India, and there is one just before and after it", () => {
  const { rates, prices } = past(80);
  const model = train(rates, prices, [], rates.at(-1)![0]);
  const status = (time: string) => estimateNow(model, [Date.parse(time), 10_800], Date.parse(time));
  assert.equal(status("2026-12-26T23:59:00+05:30").status, "EXPERIMENTAL");
  assert.equal(status("2026-12-27T00:00:00+05:30").status, "SUNDAY");
  assert.equal(status("2026-12-27T23:59:00+05:30").estimate, null);
  assert.equal(status("2026-12-28T00:00:00+05:30").status, "EXPERIMENTAL");
});

test("the news moves the guess a little, its own way, and never past the limit", () => {
  const { rates, prices } = past(80);
  const now = rates.at(-1)![0] + 60_000;
  const guess = (count: number, impact: number) => {
    const stories: Stories = Array.from({ length: count }, (_, i) => [now - 60 * 60_000 + i, impact]);
    return estimateNow(train(rates, prices, stories, now), [now, 10_800], now);
  };
  const [none, one, many, bad] = [guess(0, 1), guess(1, 1), guess(500, 1), guess(500, -1)];
  assert.equal(none.news_push, null);
  assert.ok(none.estimate! < one.estimate! && one.estimate! < many.estimate! && bad.estimate! < none.estimate!);
  assert.ok(many.news_push! <= many.news_limit! && many.news_limit! < 30);
  assert.ok(Math.abs(many.estimate! - none.estimate! - many.news_push!) <= 2);
  assert.equal(newsLean([[now - 25 * 60 * 60_000, 1]], now), null);
});
