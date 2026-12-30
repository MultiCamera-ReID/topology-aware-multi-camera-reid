# Phase 5.2 full validation

Use **phase51_full** as the primary offline tracking input for Phase 6. Keep the original run for comparison. The CLI default still reproduces the baseline. Use configs/pipeline_scout_tracking.yaml explicitly for YOLOv8s at 1280.

The [Phase 5.1 full-run commands](detector_selection_results.md#next-validation) completed on CPU with four threads. Both runs passed verification. All 14,400 camera/frame/timestamp records matched in order across runs, with zero missing images or read errors. Annotation hashes, evaluation thresholds, TrackEval version, encoder, crop settings and tracker settings matched. The [baseline](automatic_tracking_results.md) used OpenCV 4.14 and the isolated worker used 4.11. These runs used the same validation window as detector selection, including the pilot frames. This is validation evidence only. No training, test or faculty frames were used.

## Results

Percentages are camera macro averages except for pooled recall below 64 pixels. Counts are totals. See the [metric definitions](../../../docs/guides/automatic_camera_processing.md).

| Metric | YOLOv8n 640 | YOLOv8s 1280 |
|---|---:|---:|
| Precision | 76.70% | 76.85% |
| Recall | 27.42% | 43.91% |
| Recall below 64 px | 4.81% | 18.29% |
| Recall at least 64 px | 81.28% | 89.44% |
| AP50 | 29.35% | 42.79% |
| IDF1 | 27.46% | 43.73% |
| HOTA | 20.10% | 32.19% |
| MOTA | 20.22% | 31.26% |
| ID switches | 1547 | 982 |
| Fragmentations | 2318 | 2335 |
| Tracking true positives | 73010 | 122131 |
| Fragments per 1000 tracking true positives | 31.75 | 19.12 |
| Tracks with descriptors | 1646/1705 | 1308/1939 |
| Tracked boxes on represented tracks | 91878/93373 | 130176/161273 |
| Pipeline FPS | 6.90 | 2.16 |
| Worker seconds | 2086 | 6666 |

The improved detector found 120,463 true positives with 40,867 false positives and 260,775 misses. Small people remain difficult. The total fragmentation count rose slightly, especially on camera 6, while the rate per match fell.

| Camera | Baseline IDF1 % | New IDF1 % | New recall % | Switches | Fragments | Excluded / tracks |
|---|---:|---:|---:|---:|---:|---:|
| 0 | 18.62 | 28.43 | 26.11 | 185 | 395 | 83/214 |
| 1 | 37.13 | 69.28 | 70.10 | 61 | 99 | 28/154 |
| 2 | 42.74 | 68.94 | 70.32 | 57 | 110 | 44/159 |
| 3 | 10.25 | 18.60 | 16.41 | 161 | 272 | 122/263 |
| 4 | 15.81 | 29.78 | 26.27 | 143 | 283 | 93/259 |
| 5 | 47.83 | 62.51 | 77.29 | 148 | 267 | 6/300 |
| 6 | 25.61 | 38.95 | 32.00 | 83 | 479 | 129/269 |
| 7 | 21.66 | 33.35 | 32.74 | 144 | 430 | 126/321 |

## Phase 6 handoff

All 631 exclusions were recorded as no_eligible_crop under the unchanged 16 by 48 pixel minimum. The worker selected 3,660 crops. The share of tracked boxes on tracks with a vector fell from 98.40% to 80.72%, although the absolute count increased by 38,298. On camera 3 the share was 75.05%. Keep all tracks in the timeline and join the 1,308 verified frozen descriptors by track key. Mark unrepresented tracks explicitly and exclude them from appearance comparisons. Assess cross-camera retrieval separately before changing crop requirements. Local IDF1 cannot establish cross-camera accuracy.

Open artifacts/runs/phase51_full/review.html locally with its crops directory. The same folder contains manifest.json, verification.json, evaluation.json, performance.json and the local comparison.json snapshot. Keep the artifacts private.
