# Phase 5 · Automatic detection and tracking results

**Local engineering gate passed.** The offline worker processed 14,400 SCOUT frames from eight cameras, generated camera-local tracks, selected crops and computed frozen descriptors without reference annotations. The separate evaluator measured substantial missed detections and identity fragmentation. This is an automatic-processing baseline, not a final accuracy acceptance claim.

## Reproduce

See the [worker and evaluation guide](../../../docs/guides/automatic_camera_processing.md) for installation and commands. The full run used main at 25819fd plus the local Phase 5 changes, CPU inference, four Torch threads, sequence 1, cameras 0–7, original indices 7800–9599 inclusive and configs/pipeline.yaml. The validation window is 180 seconds per camera at nominal 10 FPS. No held-out test or faculty frames were processed. No weights were trained.

```powershell
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$env:OMP_NUM_THREADS = '4'
$env:OPENBLAS_NUM_THREADS = '1'
.venv/Scripts/python.exe -m scripts.processing.run_pipeline --cameras 0 1 2 3 4 5 6 7 --start-frame 7800 --end-frame 9600 --run-id phase5_validation
.venv-main/Scripts/python.exe -m scripts.processing.verify_run artifacts/runs/phase5_validation
.venv-evaluation/Scripts/python.exe -m scripts.evaluation.evaluate_tracking --run-id phase5_validation
.venv-main/Scripts/python.exe -m scripts.evaluation.view_tracks artifacts/runs/phase5_validation
```

These commands document the recorded run. Choose another run ID and use the new .venv-worker for repetitions. The original full run used the pre-existing .venv with torch 2.2.2+cpu, torchvision 0.17.2+cpu, ultralytics 8.4.170, lapx 0.10.0, NumPy 1.26.4 and OpenCV 4.14.0.94. That OpenCV package declares a conflicting NumPy requirement. The isolated worker lock resolves this with OpenCV 4.11.0.86. On the 40-frame cameras 1 and 2 smoke test, the locked worker reproduced the exact detections and all 13 descriptors agreed at cosine similarity at least 0.99995. The full run was not repeated in the second environment. New runs include additional source hashes, device mapping and environment metadata.

## Outputs

| Measurement | Result |
|---|---:|
| Frames read | 14,400 |
| Missing frames / missing timestamps / backwards timestamp steps | 0 / 0 / 0 |
| Equal consecutive capture timestamps | 172 |
| Longest capture timestamp gap | 2.323 s |
| Saved person detections at confidence floor 0.10 | 159,114 |
| Camera-local tracklets | 1,705 |
| Selected PNG observations | 4,617 |
| Tracks with 1 / 2 / 3 selected observations | 113 / 95 / 1,438 |
| Excluded from embedding due to minimum crop dimensions | 59 |
| Verified 1,280-dimensional unit descriptors | 1,646 |
| Processing time including encoding | 2,085.77 s |
| End-to-end throughput | 6.90 frames/s |
| Peak worker working set | 1.18 GiB |

The verifier checks all frame keys, crop references and sizes, track-to-descriptor membership, normalization, model metadata and run counts. The local verification.json stores artifact hashes. The reader preserves repeated capture timestamps. Use frame index as a tie breaker. ByteTrack advances by frame count, so long capture gaps remain a limitation. There are no missing images in this window.

## Detection and tracking

Percentages below use the [documented protocol](../../../docs/guides/automatic_camera_processing.md). The last row averages camera percentages equally and sums counts. The height column measures recall on reference boxes at least 64 pixels tall. Every valid reference box remains in the primary score.

| Camera | Tracks | Precision | Recall | Recall H≥64 | AP50 | IDF1 | HOTA | MOTA | Switches | Fragments |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 276 | 79.92 | 16.43 | 79.58 | 18.31 | 18.62 | 15.34 | 12.99 | 309 | 397 |
| 1 | 174 | 78.89 | 39.23 | 86.43 | 41.66 | 37.13 | 24.92 | 28.93 | 118 | 145 |
| 2 | 151 | 83.04 | 39.15 | 88.88 | 43.01 | 42.74 | 27.67 | 31.51 | 135 | 197 |
| 3 | 221 | 71.41 | 8.57 | 86.85 | 9.15 | 10.25 | 10.21 | 4.43 | 210 | 280 |
| 4 | 174 | 73.07 | 12.86 | 80.70 | 14.07 | 15.81 | 12.98 | 8.74 | 137 | 224 |
| 5 | 225 | 79.11 | 61.27 | 61.27 | 63.73 | 47.83 | 34.34 | 46.85 | 252 | 402 |
| 6 | 226 | 78.62 | 22.33 | 84.01 | 24.40 | 25.61 | 18.44 | 16.94 | 180 | 281 |
| 7 | 258 | 69.57 | 19.51 | 82.55 | 20.51 | 21.66 | 16.89 | 11.35 | 206 | 392 |
| All | 1705 | 76.70 | 27.42 | 81.28 | 29.35 | 27.46 | 20.10 | 20.22 | 1547 | 2318 |

At confidence 0.25, there were 72,479 true positives, 22,430 false positives and 308,759 missed boxes. One invalid reference was excluded. Only 72,794 of 381,238 valid boxes reached 64 pixels in height. Camera 3 is especially sensitive to object size. Its recall was 8.57% overall and 86.85% on the larger subset. A future detector resolution or tiling comparison should use the same full denominators, locked evaluation rules and measured throughput. The subset alone does not establish success.

TrackEval reported 2,316 fragmentations. The additional visible-miss counter found 2,318 including empty-output intervals. A local track can switch people. Three selected crops from one track are not necessarily three clean examples of a single person. Never compare Phase 4 annotated retrieval accuracy directly to these detection and tracking metrics.

## Handoff

- Open artifacts/runs/phase5_validation/review.html locally to inspect the eight cameras, selected observations and exclusions. Keep all imagery private.
- Phase 6 should load complete runs only, pair descriptors by the stored track key, and keep the 59 unrepresented tracks explicit. Evaluate automatic and annotated tracklets separately. A local track count is not a count of people.
- The cameras 0 and 6 pilot used 100 frames each and produced 46 tracks and 45 descriptors. This verifies processing of separated views. It does not establish an actual cross-camera handoff.
- The main suite with database enabled passed 25 tests with three dependency-specific skips. The worker passed all six worker tests and a generated-video integration case including duplicate-run protection. The separate evaluator passed all three metric tests. All skipped cases ran in their dedicated environments.
