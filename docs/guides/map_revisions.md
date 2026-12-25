# Manual calibration and map revisions

Open **Map**, choose a completed recording and select **Edit map & revisions**.
The original graph remains available through **Back to original graph**.

## Set the layout

1. Upload a PNG, JPEG, PDF or simple SVG up to 6 MiB. The Linux backend renders
   the first PDF page. The SVG subset supports basic shapes, paths and text.
   Export complex drawings as PNG. Only the sanitized PNG is stored, including
   previews uploaded before a revision is saved.
2. Choose **Calibrate scale**, click two known points, enter the measured
   separation in metres and choose **Set scale**. Use a uniformly scaled plan.
3. Drag camera markers or focus a marker and use the arrow keys. Camera
   coordinates are fractions of the plan dimensions. Changing the plan,
   scale or markers alone preserves the original scores and any existing review.

## Edit routes and review results

1. Choose **From** and **To**. Set a travel link, overlapping views or a blocked
   path. Choose **Use original** to remove an override. Rules apply in one
   direction. For a two-way change edit both directions. Direction follows
   the earlier track midpoint, with camera number breaking exact ties.
2. Set minimum and maximum exit-to-entry times in seconds. The inherited
   clock tolerance applies. A travel link excludes conflicting simultaneous
   tracks. An overlapping link allows shared visibility. A blocked path
   excludes a match in that direction.
3. Optionally enter a measured travel distance and maximum speed. **Copy
   straight-line distance** takes a snapshot of the scaled camera separation.
   This may differ from the gap between camera views or the walkable distance.
   Verify the distance before confirming it. Later layout edits never update
   confirmed values automatically.
4. Review the proposed changes and **Save immutable revision**. The selector
   lists revisions for this recording. Switching revisions replaces the draft.
   **Revert to previous** opens the parent without deleting later revisions.
   To start over select **Original**. Reloading the editor starts at the original.
5. Choose **Reassociate saved tracks** to calculate a separate combined
   association with saved tracks and appearance descriptors. The review shows
   group counts, reasons and before/after memberships. A change means that the
   set of tracks in a group changed. Group identifiers are local to each result.
   Reopening the same scoring version reuses its stored result.

Reviews are exploratory and limited to 4,000 tracks because the interactive
solver compares pairs in memory. Original person numbers, search, stories,
evaluation and encoder comparisons remain tied to the original graph.
No video processing or native worker restart is needed for a review.

## Deployment and checks

The backend applies migration `0005_maps` on Docker startup. The renderer runs
as an unprivileged Linux child with CPU, memory and wall-time limits. A seccomp
filter restricts network and process creation. The backend image installs
`requirements-plans.txt`. Inputs above 16 megapixels are rejected for raster
images. Output is bounded to 1,600 pixels per side.

Run `tests/unit/test_map_revisions.py` for scoring and layout invariants.
The Chrome test `web/tests/map_editor.py` writes to a disposable recording.
Set `SCOUT_WEB_URL` and `MAP_TEST_RUN` to a fixture with two linked tracks,
one in each camera, where camera 0 precedes camera 1. It verifies dragging,
calibration, confirmation, blocked reassociation, rollback, persisted review,
mobile width and rejection of unsafe plans.
