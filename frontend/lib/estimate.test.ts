import assert from "node:assert/strict";
import { test } from "node:test";
import { type Series, estimateNow, train } from "./server/estimate.ts";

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
