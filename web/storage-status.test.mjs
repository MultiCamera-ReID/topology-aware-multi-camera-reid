import assert from "node:assert/strict";
import test from "node:test";
import { describeStorageLimit } from "./ui-format.ts";

const status = changes => describeStorageLimit({
  readError: "", freeBytes: 200, reserveBytes: 100, diskPaused: false,
  usedBytes: 10, limitBytes: 100, unmeasuredCrops: 0, ...changes,
});

test("storage distinguishes available space from the actual constraint", () => {
  assert.equal(status({}).limitingResource, "Within storage limits");
  assert.match(status({usedBytes: 100}).limitingResource, /site allowance/);
  assert.match(status({freeBytes: 99}).limitingResource, /disk below reserve/);
  assert.equal(status({freeBytes: null}).key, "unknown");
  assert.equal(status({unmeasuredCrops: 1}).key, "unknown");
  assert.equal(status({readError: "offline"}).key, "unknown");
});
