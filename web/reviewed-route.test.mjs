import test from "node:test";
import assert from "node:assert/strict";
import { chronological, hasRouteGap, visitLayout } from "./archive-journey-route.ts";

test("return visits retain grid numbers, skip connecting cameras and mark gaps", () => {
  const visit = (track_id, camera_id, gridNumber, minute) => ({
    track_id, camera_id, gridNumber, observed_at: `2026-12-30T00:0${minute}:00Z`,
  });
  const first = visit("lock", "A", undefined, 0);
  const second = visit("out", "B", 19, 2);
  const last = visit("back", "A", 3, 4);
  const visits = chronological([last, first, second]);
  assert.deepEqual(visits.map(v => v.gridNumber), [undefined, 19, 3]);
  const layout = {A:{x:100,y:120}, C:{x:330,y:120}, B:{x:580,y:120}};
  const points = visitLayout(visits, layout);
  assert.deepEqual([...points.keys()].sort(), ["back", "lock", "out"]);
  assert.notDeepEqual(points.get("lock"), points.get("back"));
  const coverage = [{camera_id:"B", index_gaps:[
    {starts_at:"2026-12-30T00:01:00Z",ends_at:second.observed_at,reason:"missing"},
  ]}];
  assert(hasRouteGap(first, second, coverage));
  assert(!hasRouteGap(second, last, coverage));
});
