import test from "node:test";
import assert from "node:assert/strict";
import { batchSize, rememberDecision, reviewBatch, withVerdict } from "./sighting-review.ts";

test("undo restores the exact decision by track, including absent decisions", () => {
  const original = Object.freeze({ b: "accepted", c: "rejected" });
  let decisions = original;
  let history = [];
  const previousStates = [];
  for (const [track, verdict, layer] of [
    ["a", "rejected", "possible"],
    ["b", "rejected", "reviewed"],
    ["c", "accepted", "rejected"],
    ["b", undefined, "rejected"],
    ["b", "accepted", "possible"],
  ]) {
    previousStates.push({ decisions, layer });
    history = rememberDecision(history, track, decisions[track], layer);
    decisions = withVerdict(decisions, track, verdict);
  }
  assert.deepEqual(decisions, { a: "rejected", b: "accepted", c: "accepted" });
  while (history.length) {
    const edit = history.pop();
    decisions = withVerdict(decisions, edit.track, edit.previous);
    assert.deepEqual({ decisions, layer: edit.layer }, previousStates.pop());
  }
  assert.deepEqual(decisions, original);
});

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
