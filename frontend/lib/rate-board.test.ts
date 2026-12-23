import assert from "node:assert/strict";
import test from "node:test";
import { applyLiveUpdates, applySnapshot, believable, buildBoardGroups, changeSinceDayBefore, dayAndTime, dayName, dayRange, findMoves, grtRows, gstPercent, headline, isLive, isOutOfDate, newestCheck, newsLean, newsSides, oldRateNote, rangePosition, rupees, shareRate, weightRows, type BoardRate, whyNoRateToday } from "./rate-board.ts";

const rate = (over: Partial<BoardRate>): BoardRate => ({
  product_id: "world_gold", city_code: "ALL_INDIA", latest_price: 3595.39, currency: "USD",
  last_collected_at: "2026-12-22T16:30:56Z", ...over,
});

test("each city row gets its own rate and missing rates stay empty", () => {
  const groups = buildBoardGroups([
    rate({ product_id: "bar_100g", city_code: "MUMBAI", latest_price: 12780.95 }),
    rate({ product_id: "bar_100g", city_code: "CHENNAI", latest_price: 12770 }),
  ]);
  const bars = groups.find((g) => g.key === "bars")!.rows;
  assert.equal(bars.find((r) => r.key.endsWith("MUMBAI"))?.rate?.latest_price, 12780.95);
  assert.equal(bars.find((r) => r.key.endsWith("CHENNAI"))?.rate?.latest_price, 12770);
  assert.equal(bars.find((r) => r.key.endsWith("HYDERABAD"))?.rate, undefined);
});

test("a rate last collected weeks ago is out of date", () => {
  const old = rate({ last_collected_at: "2026-11-28T14:11:10" });
  const newest = newestCheck([old, rate({})]);
  assert.equal(isOutOfDate(old, newest), true);
  assert.equal(isOutOfDate(rate({}), newest), false);
});

test("only prices that changed flash, buying and selling separately", () => {
  const before = [rate({ buy_price: 3589.41, latest_price: 3589.79 }), rate({ product_id: "dollar", latest_price: 92.75 })];
  const after = applyLiveUpdates(before, [
    { city_code: "ALL_INDIA", product_id: "world_gold", buy_price: 3589.42, latest_price: 3589.71, last_collected_at: "2026-12-22T18:28:49Z" },
  ]);
  assert.deepEqual(findMoves(before, after), { "ALL_INDIA/world_gold": { buy: "up", sell: "down" } });
  assert.deepEqual(findMoves(after, after), {});
  assert.deepEqual(findMoves([], after), {}); // first load is not a change
});

test("an older price never replaces a newer one", () => {
  const live = rate({ latest_price: 3590.44, last_collected_at: "2026-12-22T18:28:59Z" });
  const old = rate({ latest_price: 3595.39 });
  assert.equal(applySnapshot([live], [old])[0].latest_price, 3590.44);
  assert.equal(applyLiveUpdates([live], [old])[0].latest_price, 3590.44);
});

test("a live bar price stretches the day's own high and low", () => {
  const [bar] = applyLiveUpdates(
    [rate({ day_high: 12822.2, day_low: 12739.1, day_checks: 7 })],
    [rate({ latest_price: 12700, last_collected_at: "2026-12-22T18:28:59Z" })],
  );
  assert.deepEqual([bar.day_high, bar.day_low], [12822.2, 12700]);
});

test("live means read in the last 30 seconds", () => {
  const now = Date.parse("2026-12-22T18:29:00Z");
  assert.equal(isLive(now - 6000, now), true);
  assert.equal(isLive(now - 60000, now), false);
  assert.equal(isLive(null, now), false);
});

test("high and low need at least two checks", () => {
  assert.equal(dayRange(rate({ day_high: 3595.39, day_low: 3595.39, day_checks: 1 }), 2), null);
  assert.deepEqual(dayRange(rate({ day_high: 3610.78, day_low: 3594.56, day_checks: 7 }), 2), { high: "3,610.78", low: "3,594.56" });
});

test("times are in Indian time and name the day when it is not today", () => {
  const now = Date.parse("2026-12-22T16:40:00Z");
  assert.equal(dayAndTime(Date.parse("2026-12-22T16:30:00Z"), now), "10:00 pm today");
  assert.equal(dayAndTime(Date.parse("2026-11-28T14:11:00Z"), now), "7:41 pm, 28 Nov");
});

test("GRT rates come out in order and missing ones are left out", () => {
  const seen = (canonical_product_id: string, price_per_gram: number) => ({ canonical_product_id, price_per_gram, observed_at: "2026-12-22T16:34:57Z" });
  assert.deepEqual(grtRows([seen("GRT_SILVER", 160), seen("GRT_GOLD_22K", 11540), seen("OTHER", 1)]), [
    { label: "Gold 22K", price: 11540 },
    { label: "Silver", price: 160 },
  ]);
  assert.deepEqual(grtRows([]), []);
});

test("news is split by direction, newest first, and unsafe links are dropped", () => {
  const story = (title: string, directional_implication: string, hour: number, url = "https://example.com/a") => ({
    title, directional_implication, url, source: "Mint", published_at: `2026-12-23T0${hour}:00:00Z`,
  });
  const [up, down] = newsSides([
    story("old", "BULLISH", 1), story("new", "BULLISH", 5), story("falls", "BEARISH", 2),
    story("unclear", "UNCERTAIN", 3), story("bad", "BULLISH", 6, "javascript:alert(1)"),
  ]);
  assert.deepEqual(up.stories.map((s) => s.title), ["new", "old"]);
  assert.deepEqual(down.stories.map((s) => s.title), ["falls"]);
});

test("the paper's name is not shown twice", () => {
  assert.equal(headline({ title: "Fed cuts rates - Mint", source: "Mint" }), "Fed cuts rates");
  assert.equal(headline({ title: "Fed cuts rates - again", source: "Mint" }), "Fed cuts rates - again");
});

test("days are named by the date in India", () => {
  const now = Date.parse("2026-12-22T19:00:00Z"); // 12:30 am on the 23rd in India
  assert.equal(dayName("2026-12-23", now), "Today");
  assert.equal(dayName("2026-12-22", now), "Yesterday");
  assert.match(dayName("2026-12-19", now), /Sat.*19 Dec/);
});

test("the change is from the last rate of an earlier day, not from another rate the same day", () => {
  const today = rate({ product_id: "rate_22k", latest_price: 11560, source_published_at: "2026-12-23T04:39:18Z" });
  const days = [{ date: "2026-12-23", rate: 11550 }, { date: "2026-12-22", rate: 11540 }];
  assert.deepEqual(changeSinceDayBefore(today, days), { amount: 20, date: "2026-12-22" });
  assert.equal(changeSinceDayBefore(today, days.slice(0, 1)), null);
  assert.equal(changeSinceDayBefore(undefined, days), null);
});

test("weights are worked out from the rate for 1 gram", () => {
  const [one, sovereign] = weightRows(rate({ latest_price: 11560 }), rate({ latest_price: 11906.8 }), 20, [["1 gram", 1], ["8 grams", 8]]);
  assert.deepEqual(one, { label: "1 gram", before: 11540, price: 11560, change: 20, withGst: 11906.8 });
  assert.equal(sovereign.before, 92320);
  assert.equal(sovereign.price, 92480);
  assert.equal(Math.round(sovereign.withGst ?? 0), 95254);
  assert.equal(sovereign.change, 160);
  assert.equal(weightRows(rate({}), undefined, null, [["1 gram", 1]])[0].withGst, null);
});

test("the news summary says which way most stories point", () => {
  const story = (directional_implication: string) => ({ title: "t", url: "https://example.com", source: "s", published_at: "2026-12-23T01:00:00Z", directional_implication });
  assert.equal(newsLean(newsSides([story("BULLISH"), story("BEARISH"), story("BEARISH")])), "More news points down: 2 of the 3 clear stories.");
  assert.equal(newsLean(newsSides([story("BULLISH")])), "More news points up: 1 of the 1 clear story.");
  assert.equal(newsLean(newsSides([story("BULLISH"), story("BEARISH")])), "Evenly split: 1 up and 1 down.");
});

test("the day's range places the price between low and high", () => {
  assert.equal(rangePosition(rate({ latest_price: 105, day_low: 100, day_high: 110 })), 50);
  assert.equal(rangePosition(rate({ latest_price: 120, day_low: 100, day_high: 110 })), 100);
  assert.equal(rangePosition(rate({ latest_price: 100, day_low: 100, day_high: 100 })), 50);
});

test("paise show only on small amounts", () => {
  assert.equal(rupees(164.8), "₹164.80");
  assert.equal(rupees(160), "₹160");
  assert.equal(rupees(11906.8), "₹11,907");
});

test("cities with one price share a row, and split again when a price differs", () => {
  const cities = ["CHENNAI", "BENGALURU", "MUMBAI", "COIMBATORE", "HYDERABAD"];
  const bars = (prices: number[]) => buildBoardGroups(cities.map((city_code, i) => rate({ product_id: "bar_100g", city_code, latest_price: prices[i] })))[2].rows.slice(1);
  const same = bars([12777, 12777, 12777, 12777, 12777]);
  assert.equal(same.length, 1);
  assert.match(same[0].note ?? "", /Chennai, Bengaluru, Mumbai, Coimbatore and Hyderabad/);
  assert.equal(bars([12777, 12777, 12780, 12777, 12777]).length, 5);
});

test("a shared rate carries the day it was set, not today", () => {
  const gold = rate({ product_id: "rate_22k", latest_price: 11600, source_published_at: "2026-12-23T19:00:00Z" });
  assert.deepEqual(shareRate([gold]), { price: "₹11,600", day: "24 December", date: "2026-12-24" });
  assert.equal(shareRate([]), null);
});

test("GST is worked out from the prices", () => {
  assert.equal(gstPercent(rate({ latest_price: 11560 }), rate({ latest_price: 11906.8 })), "3%");
  assert.equal(gstPercent(rate({ latest_price: 10000 }), rate({ latest_price: 10500 })), "5%");
  assert.equal(gstPercent(undefined, undefined), "");
});

test("says whose rate is on show and why: Sunday, still early, a holiday, or a failed check", () => {
  const at = (time: string) => Date.parse(`2026-12-${time}:00+05:30`);
  const thursday = at("24T10:05");
  const looked = at("25T10:47");
  assert.equal(whyNoRateToday(thursday, at("24T23:50"), null), null);
  assert.equal(oldRateNote(thursday, at("24T23:50"), null), null);
  assert.equal(whyNoRateToday(thursday, at("25T00:10"), thursday), "early");
  assert.equal(whyNoRateToday(thursday, at("25T11:14"), looked), "early");
  assert.equal(whyNoRateToday(thursday, at("25T11:15"), looked), "holiday");
  // Never a holiday when nobody looked, or only looked before the rate is usually out
  assert.equal(whyNoRateToday(thursday, at("25T11:15"), thursday), "unchecked");
  assert.equal(whyNoRateToday(thursday, at("25T11:15"), at("25T09:47")), "unchecked");
  assert.equal(whyNoRateToday(thursday, at("25T11:15"), null), "unchecked");
  assert.match(oldRateNote(thursday, at("25T12:00"), looked)!, /^Due to a holiday, this is yesterday’s rate\./);
  // Sunday names the day the rate is really from: Saturday, or Friday when Saturday had none
  assert.match(oldRateNote(at("26T09:40"), at("27T09:00"), null)!, /^The market is closed on Sundays, so this is Saturday’s rate\./);
  assert.match(oldRateNote(at("25T09:40"), at("27T09:00"), null)!, /this is Friday’s rate/);
  // A Monday holiday after a Sunday
  assert.match(oldRateNote(at("26T09:40"), at("28T12:00"), at("28T10:47"))!, /^Due to a holiday, this is Saturday’s rate/);
  assert.match(oldRateNote(at("15T09:40"), at("28T12:00"), at("28T10:47"))!, /this is the rate from 15 December/);
});

test("a live price far from the last saved one is not believed", () => {
  const rate = (product_id: string, latest_price: number): BoardRate => ({ product_id, city_code: "ALL_INDIA", latest_price });
  const saved = [rate("world_gold", 3600), rate("world_silver", 41)];
  const kept = (gold: number, silver: number) => believable([rate("world_gold", gold), rate("world_silver", silver)], saved).map((r) => r.product_id);
  assert.deepEqual(kept(3700, 47), ["world_gold", "world_silver"]);
  assert.deepEqual(kept(4200, 60), []);
  assert.equal(believable([rate("dollar", 92)], saved).length, 1);
});
