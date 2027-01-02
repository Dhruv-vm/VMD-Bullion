import assert from "node:assert/strict";
import { test } from "node:test";
import { KEPT_MS, type KeptPage, keepPage, keptPage } from "./server/kept-page.ts";
import { setHost } from "./server/runtime.ts";

const page: KeptPage = { at: 1_000_000, ratesAt: 999_000, headers: [["content-type", "text/html"]], html: "<p>page</p>" };

function storeFor(id?: string, saved = new Map<string, string>()) {
  setHost({ VERSION: id ? { id } : undefined, RATES: { get: async (key) => JSON.parse(saved.get(key) ?? "null"), put: async (key, value) => void saved.set(key, value) } });
  return saved;
}

test("a kept page is used until it is old or the rates have changed", async () => {
  storeFor("v1");
  await keepPage("gold", page);
  assert.deepEqual(await keptPage("gold", 999_000, page.at + 1000), page);
  assert.equal(await keptPage("gold", 999_001, page.at + 1000), null);
  assert.equal(await keptPage("gold", 999_000, page.at + KEPT_MS), null);
  assert.equal(await keptPage("silver", 999_000, page.at + 1000), null);
});

test("a new version never shows the page of the one before", async () => {
  const saved = storeFor("v1");
  await keepPage("gold", page);
  storeFor("v2", saved);
  assert.equal(await keptPage("gold", 0, page.at), null);
  assert.equal(storeFor(undefined).size, 0);
  await keepPage("gold", page);
  assert.equal(await keptPage("gold", 0, page.at), null);
});

test("a store that fails means the page is drawn, not an error", async () => {
  setHost({ VERSION: { id: "v1" }, RATES: { get: async () => { throw new Error("down"); }, put: async () => {} } });
  assert.equal(await keptPage("gold", 0, page.at), null);
});

test("a page from before midnight in India is not used after it", async () => {
  storeFor("v1");
  const midnight = Date.UTC(2027, 0, 4, 18, 30);
  const late = { ...page, at: midnight - 60_000 };
  await keepPage("gold", late);
  assert.deepEqual(await keptPage("gold", 0, midnight - 1), late);
  assert.equal(await keptPage("gold", 0, midnight), null);
});
