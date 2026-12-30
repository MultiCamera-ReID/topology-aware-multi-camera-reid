# R6c — Automatic camera-map suggestions

Open **Camera map → Automatic map suggestions**. Enable updates, choose 2–24 cameras and a window of 1–12 hours, confirm clock synchronization, and save. The window ends at the newest searchable segment from the selected cameras, so the feature works with historical demo footage as well as newly arriving footage. Use the indexing schedule in Setup to make footage searchable.

Each refresh shows the camera pairs recalculated and the pairs whose previous evidence was reused. Suggestions identify new or changed evidence and whether the connection already appears on the published map. A withdrawn suggestion can still appear on the published map until an operator edits it. Open the examples, add a connection to the draft or reject it. Rejections persist for that site and can be restored from **Rejected connections**. The map editor's **Review changes** and **Publish map** remain the publication steps.

Disable updates in the same panel. This stops automatic processing and releases its pair checkpoints. One-time generation remains available. Indexing has its own controls.

## Refresh behavior

- The default is off. The API checks enabled sites for compatible completed archive work about every 20 seconds. The initial refresh builds a baseline. Unchanged indexed scope creates no new report. The existing generation worker processes one pair per checkpoint.
- The refresh reuses R6b's bounded chronological sampling, matching and evidence rules. Camera-pair checkpoints include the selected track IDs, tracking and appearance work IDs and attempt numbers, model, preprocessing and clock verification. A new source revision or feature attempt changes the relevant checkpoint keys. Identical retries reuse evidence. Changes in the rolling window can affect several cameras at once.
- Each report is rebuilt from the current bounded pair results, so expired and replaced evidence stops contributing. If fewer than two cameras still have tracks, a completed empty report can withdraw earlier suggestions. Source conflicts and insufficient evidence-volume space pause refreshes and explain the blocker in the panel.
- Automatic refreshes share the site's one-run slot with manual generation. The database keeps one temporary checkpoint per eligible camera pair, up to eight terminal automatic reports per site and a seven-day expiry for each run. Original footage, crops and vectors stay under the existing archive and cache rules.
- The worker writes suggestions and checkpoints. The editor writes the local draft when the operator accepts a suggestion. The existing publication API writes the versioned camera map. Existing manual connections, camera positions and reviewed search data are preserved.

## Verification

- Chrome exercised the opt-in defaults, clock requirement, saved settings, waiting for footage and opt-out. The test site kept its published map.
- The eight-camera Sequence 1 archive produced an initial 28-pair report. Indexing the segment containing 12:44–12:45 on Camera 1 triggered a second report. It reused 21 unaffected pairs and recalculated the seven involving Camera 1. Replaying a rejection request stored one decision, which survived the refresh and could be restored.
- On a disposable two-camera site, reimporting the same clip left the report ID unchanged. Replacing one copied clip produced an empty report after its earlier index was superseded. Indexing the replacement recalculated the affected pair. Both published maps kept their original revisions.
- The pinned historical search retained the same work status and coverage across the eight-camera refresh. Its saved journey remained readable.
- Unit fixtures cover appearance ambiguity, clocks, direction, overlap, repeated evidence, cache invalidation and the distinction between new, revised and withdrawn suggestions. TypeScript and the production build passed. The feature remains experimental pending independent route and clock qualification.
