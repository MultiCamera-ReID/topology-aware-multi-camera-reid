import test from "node:test";
import assert from "node:assert/strict";
import { batchSize, reviewBatch } from "./sighting-review.ts";

function fixture(count) {
  return Array.from({ length: count }, (_, index) => ({
    track_id: String(index), camera: index % 8,
    observed_at: new Date(index * 60000).toISOString(),
    similarity: (100 - index) / 100, topology_score: index / count,
    confidence: 1,
  }));
}

test("only three of thirty qualify, even with a stronger map score below the cutoff", () => {
  const rows = fixture(30);
  const batch = reviewBatch(rows, {}, .98, false, batchSize);
  assert.deepEqual(batch.visible.map(x => x.track_id), ["2", "1", "0"]);
  assert.equal(batch.weaker, 27);
  const expanded = reviewBatch(rows, {}, .98, true, batchSize);
  assert.deepEqual(expanded.visible.slice(0, 3), batch.visible);
  assert.equal(expanded.total, 30);
});

test("empty and reversible without changing operator decisions", () => {
  const choices = Object.freeze({0: "accepted", 1: "rejected"});
  const rows = fixture(30);
  assert.equal(reviewBatch(rows, choices, .99, false, batchSize).visible.length, 0);
  assert.equal(reviewBatch(rows, choices, .99, true, batchSize).total, 28);
  assert.equal(reviewBatch(rows, choices, null, false, batchSize).total, 28);
});

test("more than thirty qualifying across batches, duplicate tracks and repeat visits", () => {
  const rows = fixture(120);
  rows.push({...rows[0], similarity: .01});
  const first = reviewBatch(rows, {}, .5, false, batchSize);
  const all = reviewBatch(rows.reverse(), {}, .5, false, 60);
  assert.equal(all.visible.length, 51);
  assert.deepEqual(first.visible, all.visible.slice(0, batchSize));
  assert.equal(all.visible.filter(x => x.camera === 0).length, 7);
});
