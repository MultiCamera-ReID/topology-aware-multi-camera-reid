// Run with Node 22.18+ using node --test web/search-window.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { searchWindow } from "./search-window.ts";

const midnight = "2026-12-30T00:00";
const check = (end) => searchWindow(midnight, end, "Asia/Kolkata");

test("optional dates, missing bounds and invalid durations", () => {
  assert.equal(searchWindow("", "", "UTC").error, "");
  assert.match(check("").error, /end time/);
  assert.match(searchWindow("", midnight, "UTC").error, /start time/);
  assert.match(check(midnight).error, /same/);
  assert.match(check("2026-12-29T23:59").error, /before/);
  assert.match(check("2027-01-30T00:00:01").error, /31 days/);
  assert.equal(check("2027-01-30T00:00").error, "");
});

test("midnight, overnight, full day and exact prepared intervals", () => {
  assert.deepEqual(check("2026-12-30T00:05"), { error: "", duration: "5 min" });
  assert.equal(check("2026-12-31T00:00").duration, "1 d");
  assert.equal(searchWindow("2026-12-30T23:59", "2026-12-31T00:01", "UTC").duration, "2 min");
  assert.equal(searchWindow("", "", "UTC", {
    start: "2026-12-30T01:00:00.250Z", end: "2026-12-30T01:00:00.500Z",
  }).duration, "<1 sec");
});

test("site clock rejects missing and repeated wall times", () => {
  const zone = "America/New_York";
  assert.match(searchWindow("2026-03-08T02:15", "2026-03-08T04:00", zone).error, /unambiguous/);
  assert.match(searchWindow("2026-11-01T01:15", "2026-11-01T04:00", zone).error, /unambiguous/);
  assert.equal(searchWindow("2026-03-08T00:00", "2026-03-09T00:00", zone).duration, "23 hr");
});
