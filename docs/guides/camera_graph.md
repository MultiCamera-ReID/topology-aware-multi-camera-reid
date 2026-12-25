# Camera connectivity

Open **Map** and choose a completed recording. Hover over a route, focus its
button or tap it to inspect the evidence. Arrows indicate direction and dashed
lines indicate overlapping visibility. The diagram uses schematic positions.
Existing runs retain their original graph. Process a new video run to estimate
links using the updated worker.

## How the worker estimates links

The worker verifies camera-local tracking and appearance descriptors before
cross-camera association. It excludes cameras with identical known file hashes.
Synchronize cameras using recording offsets first. Clock drift can produce
misleading travel times or hide simultaneous detections.

* Tracks need three increasing timestamps with detection confidence at least
  0.60. Across each camera pair, matches must be mutual best choices with
  cosine similarity at least 0.90 and a runner-up margin of 0.035 on both sides.
* Matched groups containing multiple tracks from one camera are ambiguous and
  excluded. A matched intervening track suppresses a direct shortcut.
  Separate groups approximate independent observations. They cannot guarantee
  distinct people. Similar clothing and fragmented tracks can bias estimates.
* Three groups with positive exit-to-entry gaps up to 120 seconds support
  a direction. The map reports the 5th, 50th and 95th percentiles. Entry and
  exit counts use the bottom center of each bounding box in a 3-by-3 image grid.
* Overlap needs three groups with at least three paired detections each,
  within 150 ms and spanning at least 400 ms. It supports both directions.
  Evidence below threshold is retained in graph metadata without adding a link.
* Uncertainty is high for fewer than six supporting groups or a travel range
  wider than both two seconds and the median. Otherwise it is moderate.
  Estimated links provide soft evidence. Only calibrated distances enable speed
  checks. Missing links leave routes unresolved.

The association folder stores `graph.json` alongside the run. The estimated
graph ID covers the nodes, edges, settings, evidence and source fingerprints.
Single-camera and insufficient-evidence graphs retain all camera nodes.
SCOUT runs keep their existing `scout-geometry-v1` calibration.

## Register a prior

Run these commands from the project root with the main environment active.
Use a separate original tracking directory for development footage.

```powershell
python -m scripts.processing.camera_graph --run <development-tracking-directory> --development
python -m scripts.processing.camera_graph --spec route.json
```

Each command prints the graph ID and writes to `artifacts/graphs/<id>.json`.
Supply that ID in the video registration field `graph_id` with matching
camera numbers. Keep camera locations and clock conventions consistent.
Re-encoding must preserve the original graph selection.

Example `route.json` with travel times in seconds

```json
{
  "version": "manual-video-v1",
  "cameras": [0, 1],
  "edges": [
    {"source": 0, "target": 1, "adjacent": true, "overlap": false, "seconds": [3, 5, 9]}
  ]
}
```

Use `calibrated-video-v1` with a top-level `calibration_sha256` and a measured
`gap_m` on every edge for calibrated video. Use `uncalibrated-video-v1` with
empty edges for explicitly unknown connectivity.

For formal video association use `--formal` with the association command.
Same-run `estimated-video-v1` graphs are exploratory. Development estimates
require different run IDs, distinct tracklet hashes and disjoint source file
hashes. Check the split independently because re-encoded or overlapping clips
can have different hashes.
