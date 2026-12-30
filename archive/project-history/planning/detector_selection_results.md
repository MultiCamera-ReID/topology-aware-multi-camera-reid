# Phase 5.1 detector selection

**Advance YOLOv8s at 1280 to full validation.** It ranked first by camera-macro IDF1, with HOTA as the tie-breaker. IDF1 improved on every camera by 7.13 to 29.19 percentage points over A. The candidate is in configs/pipeline_phase51.yaml. The default and [Phase 5 baseline](automatic_tracking_results.md) remain unchanged.

## Protocol

One fixed SCOUT sequence 1 validation window, frames 8400 through 8447 inclusive on cameras 0 through 7. All five independent CPU workers completed 384 images each without read errors. Verification passed for all runs. Camera 3 had 14 repeated timestamps and a maximum gap of 2.299 seconds. Keep these frames and use the recorded timestamps in later association work.

Only detector weights and input size varied. ByteTrack, crop selection, frozen CLIP, four worker threads and batch size four stayed fixed. No training or held-out test or faculty footage was used. See the [reproduction commands and metric definitions](../../../docs/guides/automatic_camera_processing.md). Local results are in artifacts/phase51/comparison.json and per-run evaluation.json files.

## Matched comparison

All scores below are percentages. Small recall pools 7,639 reference boxes shorter than 64 pixels. Other columns average the eight cameras equally. Precision and recall use confidence 0.25. AP50 includes saved detections down to 0.10.

| YOLOv8 variant | Precision | Recall | Small recall | AP50 | IDF1 | HOTA | MOTA |
|---|---:|---:|---:|---:|---:|---:|---:|
| A n640 | 74.28 | 33.14 | 5.54 | 33.94 | 39.35 | 34.24 | 24.00 |
| B n960 | 81.29 | 39.88 | 9.77 | 40.71 | 48.91 | 40.84 | 32.05 |
| C n1280 | 79.35 | 43.67 | 14.05 | 44.52 | 53.24 | 43.20 | 34.09 |
| D s960 | 80.55 | 43.79 | 14.26 | 44.54 | 52.62 | 42.76 | 34.05 |
| E s1280 | 77.02 | 46.62 | 16.43 | 47.29 | 55.38 | 44.14 | 36.57 |

| Run | Switches | Fragments | Tracks with vector | Tracked boxes on those tracks | Camera FPS | Pipeline FPS | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 55 | 44 | 120/123 | 2637/2708 | 10.39 | 4.87 | 1279 |
| B | 16 | 36 | 102/113 | 2812/3089 | 9.28 | 4.86 | 1308 |
| C | 17 | 35 | 94/129 | 2881/3810 | 6.27 | 4.00 | 1329 |
| D | 12 | 23 | 97/126 | 2964/3537 | 5.04 | 3.40 | 1371 |
| E | 15 | 32 | 100/146 | 2960/4004 | 2.83 | 2.24 | 1310 |

Fragments include reacquisitions after empty output. Camera FPS includes decoding, detection, tracking and crop extraction. Pipeline FPS includes model loading and frozen encoding. Peak memory is the process working set. These single runs are sensitive to system load and caching.

D had the fewest switches and fragments and covered four more boxes with vectors than E. C offers faster CPU processing with a 2.14 point IDF1 loss against E. E missed most small people and left 46 tracks without vectors. Keep exclusions explicit. Vector coverage says nothing about whether a track contains only one person.

## Next validation

This short window cannot establish long-term stability or cross-camera accuracy. Run E over the full 14,400 validation images and compare against the full Phase 5 report before changing defaults. Inspect descriptor exclusions and switches alongside IDF1 and HOTA. Keep the test and faculty partitions sealed.

```powershell
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$env:OMP_NUM_THREADS = '4'
$env:OPENBLAS_NUM_THREADS = '1'
.venv-worker/Scripts/python.exe -m scripts.processing.run_pipeline --config configs/pipeline_scout_tracking.yaml --cameras 0 1 2 3 4 5 6 7 --start-frame 7800 --end-frame 9600 --run-id phase51_full
.venv-worker/Scripts/python.exe -m scripts.processing.verify_run artifacts/runs/phase51_full
.venv-evaluation/Scripts/python.exe -m scripts.evaluation.evaluate_tracking --run-id phase51_full
.venv-worker/Scripts/python.exe -m scripts.evaluation.view_tracks artifacts/runs/phase51_full
```
