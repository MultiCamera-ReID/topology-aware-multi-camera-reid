# Phase 5 · Automatic camera processing

Run these commands from the repository root in PowerShell. Processing is offline and single-machine. Each camera is streamed independently from its source. Camera-local IDs have no cross-camera meaning.

## Environments

Use Python 3.11 and uv. Keep the worker and TrackEval separate. The CPU PyTorch worker uses NumPy 1.26 while TrackEval 1.1.0 uses NumPy 2 on Python 3.11. Keep the main application environment from [Phase 0](../../archive/project-history/planning/scout_foundation_and_evaluation.md).

```powershell
uv venv --python 3.11 .venv-worker
uv pip install --python .venv-worker/Scripts/python.exe --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match -r requirements-worker.lock
uv venv --python 3.11 .venv-evaluation
uv pip install --python .venv-evaluation/Scripts/python.exe -r requirements-evaluation.lock
uv pip check --python .venv-worker/Scripts/python.exe
uv pip check --python .venv-evaluation/Scripts/python.exe
```

Use the pinned reference checkout, models/ViT-B-16.pt and models/yolov8n.pt. The frozen encoder checks the CLIP weight checksum and upstream Git revision from configs/models.yaml. The verified local detector SHA-256 was d288c000c6f2502c6fb6879c84d1f7f97d65819a99cc4d8e2801abe8af4c1e0f. Model weights, raw data, generated outputs and the local reference checkout stay outside Git.

## Real-data commands

The CLI uses inclusive start and exclusive end frame indices. Set the SSD root in the terminal or pass --root. Every run gets its own directory. Select a fresh run ID for each repeat. Existing results are protected against overwrite.

```powershell
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$env:OMP_NUM_THREADS = '4'
$env:OPENBLAS_NUM_THREADS = '1'
$worker = '.venv-worker/Scripts/python.exe'
$evalPython = '.venv-evaluation/Scripts/python.exe'
& $worker -m scripts.processing.run_pipeline --cameras 1 2 --start-frame 7800 --end-frame 7820 --run-id smoke_01
& $worker -m scripts.processing.verify_run artifacts/runs/smoke_01
& $evalPython -m scripts.evaluation.evaluate_tracking --run-id smoke_01
& $worker -m scripts.evaluation.view_tracks artifacts/runs/smoke_01
```

Open artifacts/runs/smoke_01/review.html locally with its crops directory in place. The report uses per-camera metrics, a track selector and a filter for exclusions. Do not publish the output.

```powershell
& $worker -m scripts.processing.run_pipeline --cameras 0 1 2 3 4 5 6 7 --start-frame 7800 --end-frame 9600 --run-id validation_02
& $worker -m scripts.processing.verify_run artifacts/runs/validation_02
& $evalPython -m scripts.evaluation.evaluate_tracking --run-id validation_02
& $worker -m scripts.evaluation.view_tracks artifacts/runs/validation_02
```

Inference uses only images, timestamps and camera calibration. Reference data is opened only by the independent evaluator. The SCOUT command currently limits processing to the eight validation cameras and [7800, 9600) in sequence 1. No reserved test or faculty examples are needed. Set --threads to cap Torch CPU parallelism. The --config option accepts an alternative pipeline YAML. Store comparisons under distinct run IDs.

### Recorded video mode

A private JSON manifest maps camera numbers to video paths and optional integer microsecond offsets. Paths resolve relative to the command working directory unless absolute. All selected videos must have frames through end minus one. Offsets adjust time, not frame numbers.

```json
{
  "0": {"path": "data/raw/example/cam0.mp4", "offset_us": 0},
  "1": {"path": "data/raw/example/cam1.mp4", "offset_us": 300000}
}
```

```powershell
& $worker -m scripts.processing.run_pipeline --dataset video --video-manifest data/raw/example/videos.json --cameras 0 1 --start-frame 0 --end-frame 100 --run-id example_01
```

The reader uses presentation timestamps when available and records fallback to nominal FPS. Decode failure before the requested end fails the video run explicitly. The SCOUT reader emits an empty tracker update for a missing or corrupt JPEG. Missing capture times remain null. A second pass fetches selected frames, preserving original resolution. The label-based SCOUT evaluator accepts only completed SCOUT runs.

## Data and selection

- YOLOv8n detects people only, with input size 640, confidence floor 0.10, NMS IoU 0.70 and batches of four frames. Results remain in original half-open image coordinates.
- A fresh ByteTrack instance processes each camera in sequence. The high and new-track thresholds are 0.25. The low threshold is 0.10. The lost-track buffer is ten frames. Tune the buffer separately for non-SCOUT frame rates.
- Every local track is retained for tracking evaluation. Crop candidates must be at least 16 pixels wide and 48 high after clipping. The selector multiplies confidence, retained box area fraction and the square root of capped relative height. This is a quality heuristic. It cannot detect every occlusion. Up to three bins of time-ordered observations each contribute the highest-scoring sample. Ties prefer the earlier frame.
- PNG crops go through the frozen Phase 3 CLIP visual encoder in batches of 16. The output is a normalized mean of unit descriptors. No model updates occur. Each run keeps its own descriptor cache. Raw image memory is bounded by detector batch size. Track metadata still grows with clip length.
- The baseline uses JPEG frame numbers and timestamps in microseconds relative to the minimum frame-zero timestamp across the sequence. For Phase 6 convert microseconds to seconds once at the scoring boundary.

## Run artifacts

| Output | Purpose |
|---|---|
| manifest.json | Run status, cameras, timing, source and model configuration |
| detections.jsonl | One row per original frame, including blank frames |
| tracklets.jsonl | Local IDs, ordered tracker boxes, scores, frame references and exclusions |
| observations.jsonl and crops/ | Selected observations, quality, frame and crop paths |
| descriptors.npz | Track keys, model metadata and N by 1,280 matrix |
| performance.json | Peak process memory, wall time, throughput and descriptor count |
| errors.jsonl | Source failures and timing warnings |
| verification.json | Membership checks, frame counts, crop verification and hashes |
| evaluation.json | Independent reference-based metrics |
| review.html | Private interactive inspection |

Downstream jobs must require complete status, validate descriptor membership, match by track key and preserve missing-descriptor exclusions. Never join by row order. Do not use reference IDs at inference. Runs cannot share local track IDs without including their run and camera scope.

## Scoring protocol

Align by original camera and frame. Load SCOUT MOT columns 1–6 as frame, ID, x, y, width and height. Retain identity zero. Column seven is a placeholder in these SCOUT files. Clip to 1920 by 1080 and discard invalid extents and negative IDs. Retain small, distant and partially visible boxes. This is a local 2D validation protocol, not an official SCOUT benchmark submission.

Detector AP50 uses 101 interpolated recall points on saved predictions down to the 0.10 floor. At IoU at least 0.50, match score-ordered predictions to the highest-overlap unused box within each frame. Precision and recall use confidence at least 0.25. Report reference boxes at least 64 pixels tall as a secondary recall diagnostic only. A camera macro-average weights cameras equally.

TrackEval 1.1.0 provides IDF1, MOTA, identity switches, CLEAR counts and mean HOTA across its standard IoU thresholds. Report its original Frag as trackeval_frag. The separate fragmentations counter also counts reacquisitions after an annotated frame with no predictions. An absent ground-truth person alone does not cause a break. Tests cover the distinction. No cross-camera performance can be inferred from these local scores.

## Checks

```powershell
.venv-main/Scripts/python.exe -m pytest tests/unit -q
& $worker -m pytest tests/unit/test_tracking_pipeline.py -q
& $evalPython -m pytest tests/unit/test_tracking_metrics.py -q
```

The main environment skips optional library-specific tests. Run both dedicated suites as well. No Stage 1 or Stage 2 model training commands are involved.

## Phase 5.1 detector comparison

Use the Phase 5 environments above. Also place [YOLOv8s from Ultralytics v8.4.0](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8s.pt) in models/yolov8s.pt. The worker checks both detector SHA-256 digests before loading them. Keep all weights and artifacts local.

Run from the repository root with the SSD attached. Choose a fresh output directory for each new experiment.

```powershell
$root = 'G:/SCOUT_DATASET/scout'
$out = 'artifacts/phase51_repeat'
.venv-worker/Scripts/python.exe -m scripts.processing.benchmark_detector --root $root --output $out
.venv-evaluation/Scripts/python.exe -m scripts.evaluation.compare_detectors --root $root --output $out
Get-Content "$out/comparison.json"
```

The worker starts five independent processes in sequence. To run just the remaining variants, append e.g. `--variants d_s960 e_s1280` to the worker command. Existing configurations and run directories are protected. If a run failed midway, preserve it for diagnosis and use a fresh output directory. Keep the SSD contents unchanged between runs. Input checks cover camera metadata and timestamp files. They do not hash every JPEG.

The comparison requires all five completed runs. It checks frame coverage, crops, descriptor membership, model and code hashes, environment, timing diagnostics, tracker settings and annotation hashes. Each run receives verification.json and evaluation.json. The output directory contains comparison.json and one reusable pipeline YAML per variant. Higher camera-macro IDF1 ranks first, with HOTA breaking ties.

The [Phase 5.1 results](../../archive/project-history/planning/detector_selection_results.md) describe the sampling limits and next validation step.
