import assert from "node:assert/strict";
import test from "node:test";
import { daysIn, gapsIn, monthsBefore, nearest, placesOf, rangesFor, scaleFor } from "./rate-chart.ts";

const day = (n: number) => new Date(Date.UTC(2026, 11, 26 - n)).toISOString().slice(0, 10);
const daily = (count: number) => Array.from({ length: count }, (_, n) => ({ date: day(n), rate: 11_000 + n }));

test("a view is offered only when there is history for it", () => {
  const ids = (count: number) => rangesFor(daily(count)).map((r) => r.id);
  assert.deepEqual(ids(1), []);
  assert.deepEqual(ids(8), ["week"]);
  assert.deepEqual(ids(30), ["week", "month"]);
  assert.deepEqual(ids(99), ["week", "month", "quarter"]);
  assert.deepEqual(ids(366), ["week", "month", "quarter", "half", "year"]);
});

test("a week is seven rates and a month goes back to the same date, oldest first", () => {
  assert.deepEqual(daysIn("week", daily(40)).map((d) => d.date), [day(6), day(5), day(4), day(3), day(2), day(1), day(0)]);
  const month = daysIn("month", daily(40));
  assert.equal(month[0].date, "2026-11-26");
  assert.equal(month.at(-1)!.date, "2026-12-26");
  assert.deepEqual(daysIn("month", []), []);
});

test("months before keeps to the end of a shorter month", () => {
  assert.equal(monthsBefore("2027-03-31", 1), "2027-02-28");
  assert.equal(monthsBefore("2027-01-15", 3), "2026-10-15");
});

test("the scale has a few round prices that hold every rate", () => {
  assert.deepEqual(scaleFor([11_545, 13_880]), [11_000, 12_000, 13_000, 14_000]);
  for (const rates of [[11_485, 12_010], [157.5, 165], [160, 160], [11_550, 11_550], [9_999, 30_001]]) {
    const scale = scaleFor(rates);
    assert.ok(scale[0] <= Math.min(...rates) && scale.at(-1)! >= Math.max(...rates), `${rates}`);
    assert.ok(scale.length >= 2 && scale.length <= 6 && new Set(scale).size === scale.length, `${scale}`);
  }
});

test("each day sits at its own date, and a touch finds the nearest one", () => {
  const places = placesOf([{ date: "2026-12-01", rate: 1 }, { date: "2026-12-02", rate: 1 }, { date: "2026-12-11", rate: 1 }]);
  assert.deepEqual(places, [0, 0.1, 1]);
  assert.equal(nearest(places, -5), 0);
  assert.equal(nearest(places, 0.2), 1);
  assert.equal(nearest(places, 9), 2);
});

test("only a gap longer than a week is marked as missing", () => {
  const of = (...dates: string[]) => dates.map((date) => ({ date, rate: 1 }));
  assert.deepEqual(gapsIn(of("2026-12-24", "2026-12-26", "2026-12-28", "2027-01-04")), []);
  assert.deepEqual(gapsIn(of("2026-11-11", "2026-11-12", "2026-11-28")).map((g) => g.map((d) => d.date)), [["2026-11-12", "2026-11-28"]]);
});
