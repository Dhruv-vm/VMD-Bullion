import assert from "node:assert/strict";
import test from "node:test";
import { poll } from "./poll.ts";

const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

test("a failed load is tried again soon, a good one waits its turn", async () => {
  let calls = 0;
  const stop = poll(async () => {
    calls += 1;
    if (calls === 1) throw new Error("server starting");
    return calls >= 3;
  }, 10_000, { retryMs: 10 });
  await wait(150);
  stop();
  assert.equal(calls, 3);
});

test("nothing runs after it is stopped", async () => {
  let calls = 0;
  const stop = poll(async () => { calls += 1; return false; }, 10_000, { retryMs: 10 });
  await wait(5);
  stop();
  const seen = calls;
  await wait(60);
  assert.equal(calls, seen);
});

test("each failure in a row waits longer than the one before", async () => {
  let calls = 0;
  const stop = poll(async () => { calls += 1; return false; }, 10_000, { retryMs: 20 });
  await wait(330); // 20, 40, 80 and 160 ms, each up to a fifth longer
  stop();
  assert.ok(calls >= 4 && calls <= 5, String(calls));
});

test("a page that has its prices already waits for its first turn", async () => {
  let calls = 0;
  const stop = poll(async () => { calls += 1; return true; }, 40, { startLater: true });
  await wait(15);
  assert.equal(calls, 0);
  await wait(60);
  stop();
  assert.equal(calls, 1);
});

test("a load that hangs, as after a phone has slept, is dropped and tried again", async () => {
  let calls = 0;
  const stop = poll((signal) => { calls += 1; return calls === 1 ? new Promise(() => signal) : Promise.resolve(true); }, 10_000, { retryMs: 10, giveUpMs: 30 });
  await wait(120);
  stop();
  assert.equal(calls, 2);
});
