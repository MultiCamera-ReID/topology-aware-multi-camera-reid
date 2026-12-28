import assert from "node:assert/strict";
import test from "node:test";
import {
  describeStorageLimit,
  formatLocalInputDisplay,
  formatSiteDateTime,
  pluralCount,
} from "./ui-format.ts";

test("formatSiteDateTime formats site-local readable dates with seconds", () => {
  const formatted = formatSiteDateTime("2026-12-25T07:13:03Z", "Asia/Kolkata");
  assert.match(formatted, /25 Dec 2026, 12:43:03 PM/);
  assert.equal(formatSiteDateTime("", "UTC"), "Unknown time");
  assert.equal(formatSiteDateTime("not-a-date", "UTC"), "Unknown time");
});

test("formatLocalInputDisplay formats datetime-local values without shifting time", () => {
  assert.equal(
    formatLocalInputDisplay("2026-12-25T12:43:03", "Asia/Kolkata"),
    "25 Dec 2026, 12:43:03 PM",
  );
  assert.equal(
    formatLocalInputDisplay("2026-12-25T00:05", "UTC"),
    "25 Dec 2026, 12:05:00 AM",
  );
});

test("pluralCount handles singular, plural and custom plural forms", () => {
  assert.equal(pluralCount(1, "camera"), "1 camera");
  assert.equal(pluralCount(8, "camera"), "8 cameras");
  assert.equal(pluralCount(1, "work entry", "work entries"), "1 work entry");
  assert.equal(pluralCount(3, "work entry", "work entries"), "3 work entries");
});

test("describeStorageLimit identifies limiting resource across all states", () => {
  assert.equal(
    describeStorageLimit({
      readError: "",
      freeBytes: 10_000,
      reserveBytes: 1_000,
      diskPaused: false,
      usedBytes: 500,
      limitBytes: 2_000,
      unmeasuredCrops: 0,
    }).key,
    "healthy",
  );
  assert.equal(
    describeStorageLimit({
      readError: "",
      freeBytes: 200,
      reserveBytes: 1_000,
      diskPaused: true,
      usedBytes: 500,
      limitBytes: 2_000,
      unmeasuredCrops: 0,
    }).key,
    "disk",
  );
  assert.equal(
    describeStorageLimit({
      readError: "",
      freeBytes: 10_000,
      reserveBytes: 1_000,
      diskPaused: false,
      usedBytes: 2_000,
      limitBytes: 2_000,
      unmeasuredCrops: 0,
    }).key,
    "site",
  );
  assert.equal(
    describeStorageLimit({
      readError: "",
      freeBytes: null,
      reserveBytes: 1_000,
      diskPaused: false,
      usedBytes: 500,
      limitBytes: 2_000,
      unmeasuredCrops: 0,
    }).key,
    "unknown",
  );
  assert.equal(
    describeStorageLimit({
      readError: "",
      freeBytes: 10_000,
      reserveBytes: 1_000,
      diskPaused: false,
      usedBytes: 500,
      limitBytes: 2_000,
      unmeasuredCrops: 5,
    }).key,
    "unknown",
  );
  assert.equal(
    describeStorageLimit({
      readError: "Offline",
      freeBytes: 10_000,
      reserveBytes: 1_000,
      diskPaused: false,
      usedBytes: 500,
      limitBytes: 2_000,
      unmeasuredCrops: 0,
    }).key,
    "unknown",
  );
});
