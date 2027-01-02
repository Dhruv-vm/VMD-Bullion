import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { KEPT_MS } from "./server/kept-page.ts";
import { jobAt } from "./timer.ts";

const MINUTE = 60_000;
const START = Date.UTC(2027, 0, 4);

/** Every minute of a day at which one of the timers in wrangler.jsonc runs. */
function runs(): number[] {
  const { crons } = JSON.parse(/"triggers":\s*(\{[^}]*\})/.exec(readFileSync("wrangler.jsonc", "utf8"))![1]) as { crons: string[] };
  const all = (field: string) => new Set(field.split(",").flatMap((part) => {
    const [from, to = from] = part.split("-").map(Number);
    return Array.from({ length: to - from + 1 }, (_, i) => from + i);
  }));
  const plans = crons.map((cron) => cron.split(" ")).map(([minutes, hours]) => ({ minutes: all(minutes), hours: all(hours) }));
  return Array.from({ length: 1440 }, (_, i) => i).filter((i) => plans.some((plan) => plan.minutes.has(i % 60) && plan.hours.has(Math.floor(i / 60))));
}

test("a ready page is there all day and night", () => {
  const drawn = runs().filter((i) => jobAt(START + i * MINUTE) !== "nothing");
  drawn.forEach((at, i) => {
    const next = drawn[i + 1] ?? drawn[0] + 1440;
    assert.ok((next - at) * MINUTE < KEPT_MS, `${next - at} minutes after ${Math.floor(at / 60)}:${at % 60} UTC`);
  });
});

test("the writes of a day stay well inside the free 1,000", () => {
  const jobs = runs().map((i) => jobAt(START + i * MINUTE));
  const writes = jobs.filter((job) => job === "copy").length * 3 + jobs.filter((job) => job === "draw").length * 2;
  assert.ok(writes <= 600, String(writes));
  console.log(`writes a day: ${writes}`);
});

test("the database is read only when something may have been collected", () => {
  const hours = new Set(runs().filter((i) => jobAt(START + i * MINUTE) === "copy").map((i) => Math.floor(i / 60)));
  assert.deepEqual([...hours], [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 15]);
});

test("every rate check of the day is copied within 2 to 10 minutes", () => {
  const plan = readFileSync("../deploy/cloudflare/rate-timer/worker.js", "utf8");
  const checks = [...plan.matchAll(/"(\d\d):(\d\d)": (?:RATES|NEWS)/g)].map(([, hour, minute]) => Number(hour) * 60 + Number(minute));
  const copies = runs().filter((i) => jobAt(START + i * MINUTE) === "copy");
  assert.ok(checks.length >= 48, String(checks.length));
  for (const check of checks) {
    const wait = copies.find((i) => i > check)! - check;
    assert.ok(wait >= 2 && wait <= 10, `${Math.floor(check / 60)}:${check % 60} UTC waits ${wait} minutes`);
  }
});

test("between 9:20 am and 7 pm a new rate is never left unchecked for more than half an hour", () => {
  const plan = readFileSync("../deploy/cloudflare/rate-timer/worker.js", "utf8");
  const checks = [...plan.matchAll(/"(\d\d):(\d\d)": RATES/g)].map(([, hour, minute]) => Number(hour) * 60 + Number(minute)).filter((i) => i >= 230);
  checks.slice(1).forEach((at, i) => assert.ok(at - checks[i] <= 30, `${at}`));
});
