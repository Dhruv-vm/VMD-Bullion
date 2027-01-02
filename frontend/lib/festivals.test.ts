import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import test from "node:test";
import { cardFile, FESTIVALS, festivalOn } from "./festivals.ts";

const at = (time: string) => festivalOn(Date.parse(`${time}:00+05:30`))?.name ?? null;

test("the festival banner comes and goes at midnight in India", () => {
  assert.equal(at("2027-01-14T23:59"), null);
  assert.equal(at("2027-01-15T00:00"), "Pongal");
  assert.equal(at("2027-01-17T23:59"), "Pongal");
  assert.equal(at("2027-01-18T00:00"), null);
  assert.equal(at("2027-10-27T12:00"), "Dhanteras");
  assert.equal(at("2027-10-28T12:00"), "Deepavali");
  assert.equal(at("2027-02-10T23:59"), null);
  assert.equal(at("2027-02-11T00:00"), "Vasant Panchami");
  assert.equal(at("2027-02-12T00:00"), null);
  assert.equal(at("2027-07-04T23:59"), null);
  assert.equal(at("2027-07-05T00:00"), "Rath Yatra");
  assert.equal(at("2027-07-06T00:00"), null);
  assert.equal(at("2026-12-25T12:00"), null);
});

test("every festival has its picture, runs forwards and never overlaps the next", () => {
  FESTIVALS.forEach((f, i) => {
    assert.ok(existsSync(`public/festivals/${f.picture}.svg`), f.picture);
    if (f.wide) assert.ok(existsSync(`public/festivals/${f.wide}.svg`), f.wide);
    assert.ok(existsSync(`public${cardFile(f)}`), cardFile(f));
    assert.ok(f.from <= f.to, f.name);
    if (i > 0) assert.ok(FESTIVALS[i - 1].to < f.from, f.name);
  });
});
