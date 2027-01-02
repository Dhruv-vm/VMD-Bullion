import assert from "node:assert/strict";
import { test } from "node:test";
import { feedTime, parseFeed, smallText } from "./server/live-feed.ts";

const NOW = Date.parse("2026-12-23T18:20:00+05:30");
const LINES = [
  "3\t47\t-\t-\t12788.00\t-\t-\t-\t-\t-\t23-12-2026",
  "3\t48\t-\t-\t12771.00\t-\t-\t-\t-\t-\t23-12-2026",
  "3\t99\t-\t-\t1.00\t-\t-\t-\t-\t-\t23-12-2026",
  "2\tGOLDAPR\tGOLD\t126000\t126100\t126900\t125800\t126000\t\t\t-",
  "2\tGOLDFEB\tGOLD\t124070\t124110\t124600\t123800\t124000\t\t\t-",
  "1\tSPOT-GOLD\tGOLD($)\t3600.40\t3600.86\t3621.40\t3588.20\t3600.00\t\t\t-",
  "1\tSPOT-INR\tINR\t9.28\t9.281\t92.95\t92.70\t92.8\t\t\t-",
  '4\t4\t-\t1\t0\t\t"12/23/2026 06:16:53 PM"\t-\t-\t-\t-',
];

test("reads the live file, takes the nearest contract and drops impossible prices", () => {
  const feed = parseFeed(LINES.join("\r\n"), NOW);
  const price = Object.fromEntries(feed.rates.map((r) => [r.product_id, r.latest_price]));
  assert.deepEqual(price, { bar_1kg: 12788, bar_100g: 12771, contract_gold: 124110, world_gold: 3600.86 });
  const gold = feed.rates.find((r) => r.product_id === "world_gold");
  assert.deepEqual([gold?.buy_price, gold?.day_high, gold?.day_low], [3600.4, 3621.4, 3588.2]);
  assert.equal(feed.movedAt, Date.parse("2026-12-23T18:16:53+05:30"));
  assert.equal(feed.closed, false);
});

test("reads the closed sign, and times with the month first", () => {
  assert.equal(parseFeed('4\t4\t-\t1\t1\t\t"12/25/2026 12:05:00 AM"', NOW).closed, true);
  assert.equal(feedTime("12/25/2026 12:05:00 AM"), Date.parse("2026-12-25T00:05:00+05:30"));
  assert.equal(feedTime("25/12/2026 10:00:00 AM"), null);
  assert.equal(feedTime(""), null);
});

test("a file far too big for prices is dropped before it fills the memory", async () => {
  let sent = 0;
  const endless = new ReadableStream({ pull(controller) { sent += 1; controller.enqueue(new Uint8Array(50_000)); } });
  await assert.rejects(smallText(new Response(endless)), /too big/);
  assert.ok(sent < 10, String(sent));
  assert.equal(await smallText(new Response("1\t₹")), "1\t₹");
});
