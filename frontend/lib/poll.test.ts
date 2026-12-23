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
  }, 10_000, 10);
  await wait(150);
  stop();
  assert.equal(calls, 3);
});

test("nothing runs after it is stopped", async () => {
  let calls = 0;
  const stop = poll(async () => { calls += 1; return false; }, 10_000, 10);
  await wait(5);
  stop();
  const seen = calls;
  await wait(60);
  assert.equal(calls, seen);
});
