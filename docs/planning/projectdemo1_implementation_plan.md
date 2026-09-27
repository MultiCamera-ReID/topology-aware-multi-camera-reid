# ProjectDemo1 Incremental Implementation Plan

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Branch:** `ProjectDemo1`  
**Purpose:** Build a small, inspectable proof of person detection, camera-local tracking, pretrained OSNet appearance embeddings, and two-camera matching from the currently available clips.  
**Available data:** `CAM_01` video (11 seconds) and `CAM_02` video (8 seconds).  
**Status:** Demo-only plan; not the full V1 delivery plan.

## 1. Purpose and success boundary

This plan breaks the initial five broad phases into small implementation slices with explicit inputs, outputs, tests, and stop conditions. It is tailored to two very short videos and the actual repository state.

The current repository has Python 3.11, configuration loading, a FastAPI health shell, SQLAlchemy/Alembic foundation, Docker Compose configuration, and Streamlit shell. The following are still placeholders: video ingestion, YOLO detection adapter, ByteTrack adapter, OSNet embedding adapter, cross-camera association, global identity history, and the full pipeline command. `scripts/processing/run_pipeline.py` currently exits because processing is not implemented.

The demo goal is:

> Process both available videos, produce person detections and camera-local tracks, compute pretrained OSNet representations for selected track observations, rank cross-camera candidates, and present an honest visual result with evidence.

This is a proof of concept. It is not formal accuracy validation, a trained model, or completion of V1. The length and contents of the videos may limit what can be demonstrated; Phase 0 explicitly checks this before the team invests in the pipeline.

## 2. Corrections to the initial five-phase outline

The original five phases are a useful top-level structure, but they combine work that should be separated and make some assumptions that are not yet justified.

1. **Inspect video feasibility before installing or implementing models.** Two filenames do not prove that the same person appears in both clips, is visible for enough frames, or is large enough for useful full-body Re-ID.
2. **Do not embed every frame.** Adjacent video frames are highly redundant. First track people, then select a small reproducible number of valid observations per tracklet and aggregate their embeddings.
3. **Keep tracking camera-local.** Create/reset a ByteTrack tracker independently for each camera/video. A local track ID must never be interpreted as an identity shared across cameras.
4. **Do not assume one-to-one Hungarian matching.** Several tracklets may correspond to the same person, tracklets may be unmatched, and appearance scores are not calibrated probabilities. Start with ranked candidates and a conservative threshold/uncertain result; only add global assignment if the evidence and demo requirements justify it.
5. **Do not call a similarity result a confirmed global identity by default.** Show `candidate`, score, and decision status. A `GLOBAL_ID` label is allowed only for an accepted association under an explicitly documented demo rule and verified ground truth.
6. **Use the existing dependency/configuration boundaries.** The repository already declares Ultralytics, PyTorch, OpenCV, and `torchreid`; check installed versions and checkpoint compatibility before adding dependencies. The existing config uses `configs/models.yaml`; local weights belong under the configured model root and must not be committed.
7. **Do not create a second production architecture for this demo.** The temporary branch may use local in-memory artifacts or local JSON/CSV outputs for inspection. The V1 architecture remains FastAPI-mediated storage with PostgreSQL/pgvector; implement that only if specifically required and after domain contracts/migrations exist.
8. **Avoid claiming synchronized multi-camera time.** Two separate files may not be synchronized. Compare appearance first. Use time plausibility only if the recording clocks and timeline are known.

## 3. Inputs, local data, and exclusions

### 3.1 Local data layout

Place the original files under the ignored data root:

```text
data/
└── raw/
    └── projectdemo1/
        └── session_001/
            ├── CAM_01.mp4
            └── CAM_02.mp4
```

Record actual paths in local configuration or command-line arguments. Do not add private machine paths, raw videos, crops, embeddings, or model weights to Git.

### 3.2 Required source metadata

For each video, record:

- stable camera ID (`CAM_01` / `CAM_02`);
- source filename and local path;
- width and height;
- FPS and frame count;
- duration;
- timestamp source, if known;
- whether the video is continuous or trimmed;
- known person appearances/approximate frame ranges for demo ground truth.

If source timestamps are unavailable, use frame number and FPS as relative time within that video. Do not claim cross-camera elapsed time from unrelated file start times.

### 3.3 V1 consistency

This branch uses the stack already recorded by the repository: Python 3.11, Ultralytics YOLOv8, ByteTrack, pretrained OSNet, OpenCV, and PyTorch. V1 storage uses FastAPI plus PostgreSQL/pgvector, but ProjectDemo1 should not add direct PostgreSQL access from the processing script or create unreviewed schema changes.

### 3.4 Out of scope

- Fine-tuning or training YOLO/OSNet.
- Topology, quality-aware, pose, motion, or graph reasoning.
- Live or real-time streams.
- Database schema/API changes without a separate approved issue.
- Claims of measured generalization from two short clips.
- Forced global identity assignment when evidence is weak.

## 4. Five major phases and implementation slices

| Major phase | Slices | Result |
|---|---|---|
| 1. Data and environment readiness | 1.1-1.3 | Videos are viable, protected, and reproducible locally |
| 2. Detection and camera-local tracking | 2.1-2.4 | Inspectable person detections and tracklets per clip |
| 3. OSNet embedding extraction | 3.1-3.4 | Versioned, normalized tracklet representations |
| 4. Cross-camera candidate matching | 4.1-4.4 | Ranked and auditable candidate decisions |
| 5. Orchestration, visualization, and rehearsal | 5.1-5.4 | Reproducible demo command and faculty-ready evidence |

Follow the slices in order. Do not skip an exit gate because a later stage depends on its outputs.

# Phase 1: Data and environment readiness

## Slice 1.1: Locate and inspect the two videos

**Objective:** Confirm the actual files, codecs, lengths, and contents before building model code.

**Actions:**

1. Place the files in the local layout above.
2. Open each video with a standard player and OpenCV.
3. Record frame count, FPS, resolution, and duration using a small inspection command.
4. Sample frames at the beginning, middle, and end; note which people appear and when.
5. Confirm whether at least one identifiable person appears in both cameras and whether their body is sufficiently visible for cropping.
6. Note whether clips show the same recording event, and whether timestamps are synchronized or unknown.

**Expected files:**

```text
scripts/demo/inspect_projectdemo1_videos.py
artifacts/projectdemo1/input_manifest.json   # generated/local, ignored
```

**Validation:** Both files open; measured metadata is plausible; sampled frames are visually inspected.

**Exit gate:** The team can identify at least one same-person cross-camera example, or explicitly re-scope the faculty demo to demonstrate per-camera detection/tracking plus OSNet ranking on available crops without claiming that a verified match exists. If the same person is absent, the data cannot validate cross-camera identity matching.

## Slice 1.2: Establish data and output handling

**Objective:** Ensure repeatable local paths without exposing video or people in Git.

**Actions:**

- Confirm `.gitignore` ignores videos, local data, model weights, and artifacts (the current repository rules already cover these classes).
- Use anonymous IDs such as `P001` only in local ground-truth notes.
- Create a local input manifest mapping video to camera and session.
- Choose a deterministic run output directory under `artifacts/projectdemo1/`.
- Ensure that only code, tests, and sanitized documentation can be committed.

**Expected files:**

```text
scripts/demo/projectdemo1.yaml or CLI arguments
artifacts/projectdemo1/                 # generated/local, ignored
```

**Validation:** `git check-ignore` identifies each local video, crop, weight, and generated output as ignored.

**Exit gate:** A teammate can see the expected local layout and no sensitive media or output is staged.

## Slice 1.3: Verify runtime and model availability

**Objective:** Resolve package and checkpoint availability before implementing adapters.

**Actions:**

- Activate the repository's documented Python 3.11 environment.
- Run the foundation checks that are practical on the target machine.
- Record Python, PyTorch, torchvision, OpenCV, Ultralytics, and torchreid versions.
- Confirm YOLOv8 checkpoint access and OSNet checkpoint/source compatibility with the installed `torchreid` package.
- Check the configured local model root and expected paths; do not place weights in Git.
- Test imports and one minimal model load before developing the full pipeline.
- Use one device consistently for initial validation (CPU is valid but slower; use available CUDA only after confirming PyTorch sees it).

**Expected files:**

```text
configs/models.yaml                  # update only the approved checkpoint identifiers/path keys
models/README.md                     # record source/checkpoint acquisition details, not weights
scripts/demo/check_demo_environment.py
```

**Validation:** Imports succeed; each selected checkpoint loads; one sample inference works. If OSNet setup fails, resolve that independently before proceeding.

**Exit gate:** The demo machine can load the selected detector and pretrained OSNet checkpoint, or the plan records a specific model-availability blocker and an agreed fallback. Do not silently swap model families.

# Phase 2: Detection and camera-local tracking

## Slice 2.1: Define shared frame/detection/track contracts

**Objective:** Ensure detector, tracker, and later Re-ID code agree on data shapes and metadata.

**Minimum records:**

```text
Frame: camera_id, video_id, frame_index, relative_timestamp, image
Detection: bbox_xyxy, confidence, class_id, camera_id, frame_index, timestamp
TrackObservation: local_track_id, Detection reference
Tracklet: camera_id, local_track_id, first/last frame, observations
```

Use project-level records rather than passing Ultralytics result objects beyond the detector adapter. Bounding boxes use pixel coordinates in `x1, y1, x2, y2` order and must be clipped/validated against frame bounds.

**Likely files:**

```text
app/core/                         # shared types only if consistent with current boundaries
app/detection/
app/tracking/
tests/unit/
docs/architecture/module_interfaces.md
```

**Validation:** Unit tests cover valid/invalid boxes and metadata preservation.

**Exit gate:** Contract is documented and can represent a detection and local track without a model dependency.

## Slice 2.2: Implement and test the YOLOv8 detector adapter

**Objective:** Detect person-class boxes in a single frame.

**Actions:**

- Implement a small adapter in `app/detection/` that loads the configured YOLOv8 checkpoint lazily.
- Restrict detections to person class ID 0.
- Return project-level detections with coordinates, confidence, camera, frame, and timestamp.
- Expose device, confidence, IoU, and image size as explicit configuration/arguments.
- Validate malformed/empty outputs and reject invalid boxes.
- Avoid loading the model at module import time.

**Likely files:**

```text
app/detection/yolo_detector.py
scripts/demo/detect_video.py
tests/unit/test_yolo_detector.py
```

**Validation:** Unit tests cover person filtering, coordinate conversion, confidence, empty results, and invalid boxes. Then run a smoke pass over sampled frames from both videos and save a local debug overlay.

**Exit gate:** Both videos can be processed for person detections and the output includes camera/frame metadata. Detection quality is visually inspected; no formal detector metric is claimed without labelled boxes.

## Slice 2.3: Implement the per-camera ByteTrack adapter

**Objective:** Convert detections into camera-local tracks without accidentally sharing tracker state across cameras.

**Actions:**

- Integrate the ByteTrack path supported by the installed Ultralytics version, avoiding a second standalone tracker implementation unless necessary.
- Create a fresh tracker state for each camera/video.
- Feed detections in frame order and preserve the mapping from tracker outputs back to the project-level detection contract.
- Configure persistence explicitly; do not rely on a global tracker instance shared between clips.
- Define what happens for empty-detection frames and end-of-video finalization.

**Likely files:**

```text
app/tracking/byte_tracker.py
scripts/demo/track_video.py
tests/unit/test_byte_tracker.py
tests/integration/test_camera_tracker_isolation.py
```

**Validation:** Test tracker state isolation with two synthetic camera streams; render local track IDs on both clips; inspect for jumps and fragmentation.

**Exit gate:** Each video produces camera-scoped local tracklets. Track IDs are explicitly namespaced by camera and are not represented as cross-camera identities.

## Slice 2.4: Produce and inspect tracklets

**Objective:** Finalize tracks and identify which tracklets are usable for Re-ID.

**Actions:**

- Convert tracker observations into tracklets with first/last frame and relative times.
- Reject only invalid/too-short tracks using documented thresholds.
- Save local JSON/CSV summaries and annotated preview videos for inspection.
- Manually verify that the candidate person tracklet in each camera corresponds to the same real person; record the supporting frame/time evidence locally.

**Expected outputs:**

```text
artifacts/projectdemo1/CAM_01_tracks.json
artifacts/projectdemo1/CAM_02_tracks.json
artifacts/projectdemo1/CAM_01_tracking_preview.mp4
artifacts/projectdemo1/CAM_02_tracking_preview.mp4
```

Outputs are generated and ignored; paths are illustrative and may be refined in code.

**Exit gate:** At least one usable tracklet exists in each camera and there is a manually verified same-person pair. If not, do not proceed to claim cross-camera matching.

# Phase 3: Pretrained OSNet feature extraction

## Slice 3.1: Verify OSNet input/output contract

**Objective:** Establish exact preprocessing and embedding shape for the selected checkpoint.

**Actions:**

- Confirm checkpoint provenance, model architecture/name, expected input size, RGB/BGR order, normalization means/stds, and output dimension from the checkpoint's documented implementation.
- Do not assume normalization values solely from a filename; use the chosen checkpoint's documented preprocessing.
- Define one project-level embedding interface that returns a finite one-dimensional vector and model metadata.
- Keep checkpoint loading lazy and weights outside Git.

**Likely files:**

```text
app/reid/osnet_extractor.py
configs/models.yaml
models/README.md
tests/unit/test_osnet_contract.py
```

**Exit gate:** A known test image can be embedded and the expected shape, finite values, and preprocessing are documented.

## Slice 3.2: Select reproducible observations from tracklets

**Objective:** Limit compute and reduce redundant adjacent frames while retaining within-track variation.

**Actions:**

- Sample a small configured number of frames per tracklet (for example, up to 3-5 across the track duration, depending on track length).
- Use detector/tracker boxes, clip coordinates to frame bounds, and save full-body crops where the source permits.
- Reject empty, tiny, or badly clipped crops with simple geometric rules only.
- Record source video, camera, frame number, timestamp, tracklet ID, crop path, and sampling rule version.
- Do not add learned quality scoring.

**Likely files:**

```text
app/pipeline/observations.py
scripts/demo/extract_crops.py
tests/unit/test_crop_extraction.py
```

**Validation:** Inspect a contact sheet with source IDs and confirm crops are correct and consistently oriented.

**Exit gate:** Every embedding input crop can be traced to one detection, tracklet, frame, and camera.

## Slice 3.3: Implement OSNet embedding extraction

**Objective:** Generate normalized embeddings for selected crops.

**Actions:**

- Implement a batch inference adapter in `app/reid/`.
- Apply the verified preprocessing from Slice 3.1.
- Run model inference without gradients and in evaluation mode.
- Convert outputs to finite vectors and L2-normalize consistently.
- Record model/checkpoint and preprocessing version with each result.
- Handle invalid images and model errors explicitly.

**Likely files:**

```text
app/reid/osnet_extractor.py
scripts/demo/embed_tracklets.py
tests/unit/test_osnet_extractor.py
```

**Validation:** Test output dimension, finiteness, normalization, batch ordering, invalid crop behavior, and repeatability on the same hardware.

**Exit gate:** Every selected valid observation has a valid normalized OSNet embedding.

## Slice 3.4: Aggregate observation embeddings into tracklet embeddings

**Objective:** Make one representative vector per local tracklet without weighting redundant frames excessively.

**Actions:**

- L2-normalize observation embeddings.
- Compute the configured simple mean for each tracklet, then L2-normalize the mean vector.
- Keep per-observation vectors available for inspection.
- Record number of contributing crops and any rejected crops.
- Do not average embeddings across different tracklets before cross-camera association.

**Likely files:**

```text
app/reid/aggregation.py
scripts/demo/aggregate_tracklets.py
tests/unit/test_tracklet_embedding_aggregation.py
```

**Exit gate:** Every usable tracklet has either one valid aggregate vector or a recorded reason it was excluded.

# Phase 4: Cross-camera candidate matching

## Slice 4.1: Build camera-pair similarity matrix

**Objective:** Compare CAM_01 tracklets to CAM_02 tracklets using normalized OSNet vectors.

**Actions:**

- Compute cosine similarity for each eligible tracklet pair.
- With normalized vectors, use the vector dot product and validate values are finite and within the expected cosine range, allowing small numeric tolerance.
- Keep the matrix and row/column-to-tracklet mapping in a local result artifact.
- Do not apply a threshold or assignment in this slice.

**Likely files:**

```text
app/association/similarity.py
scripts/demo/compare_cameras.py
tests/unit/test_similarity_matrix.py
```

**Exit gate:** Similarities reproduce for a fixed input/checkpoint/configuration and can be inspected alongside crop pairs.

## Slice 4.2: Produce ranked candidates and select a conservative demo rule

**Objective:** Show candidate ranking while avoiding unsupported identity claims.

**Actions:**

- Rank the other-camera tracklets for each query tracklet.
- Exclude invalid tracklets and any same-source data if duplicate files/frames exist.
- If the videos' timeline is not synchronized, do not use cross-video timestamps as an association constraint.
- Define a demo-only decision rule using labelled examples, if there are enough examples to do so.
- Return `MATCH`, `UNCERTAIN`, or `NO_MATCH`; default to `UNCERTAIN` when evidence is insufficient.
- Record the similarity and rule/configuration version.

**Likely files:**

```text
app/association/candidate_ranking.py
app/association/decision.py
scripts/demo/rank_cross_camera.py
tests/unit/test_candidate_decision.py
```

**Exit gate:** The output is a ranked candidate list and an auditable status. A similarity score is never displayed as a probability.

## Slice 4.3: Decide whether global assignment is justified

**Objective:** Avoid forcing a one-to-one match where the data or task does not support it.

For the tiny ProjectDemo1 sample, independent per-query ranking plus an uncertainty threshold is the default. Use Hungarian/linear assignment only if all the following are true:

- there are multiple known tracklets per camera;
- the demo requirement explicitly expects one-to-one assignment;
- the score matrix contains comparable eligible pairs;
- unmatched tracklets are supported (dummy assignments/cost threshold);
- the assignment is tested against labelled pairs and can reject weak assignments.

Do not add global assignment merely because a similarity matrix exists.

**Exit gate:** The team documents either “ranked pairwise candidates only” (recommended for this demo) or the tested assignment formulation and its unmatched behavior.

## Slice 4.4: Validate against known video content

**Objective:** Verify the ranked/accepted pair against the real person appearance in the clips.

**Actions:**

- Compare top-ranked pairs with locally recorded ground truth.
- Produce a table of query tracklet, candidate tracklet, similarity, expected same/different label, and output decision.
- Count correct, incorrect, missed, and uncertain outcomes; with very few pairs, report counts rather than implying stable statistical metrics.
- Preserve negative examples if available; a demo with only positive examples cannot demonstrate false-match behavior.

**Expected output:**

```text
artifacts/projectdemo1/cross_camera_matches.csv
artifacts/projectdemo1/similarity_matrix.csv
```

**Exit gate:** Results have been checked against known clip content. Any error remains visible and is not manually changed in the output.

# Phase 5: Orchestration, visualization, and presentation

## Slice 5.1: Implement a thin local orchestration command

**Objective:** Connect validated slices without creating a second application architecture.

**Actions:**

- Make `scripts/processing/run_pipeline.py` call the modular video, detector, tracker, crop, embedding, and association components.
- Accept input/config/output paths as CLI options or load safe config through the existing configuration layer.
- Process each camera with isolated tracker state.
- Use batch OSNet inference after tracklet crop selection rather than performing unnecessary embedding inference on every frame.
- Write a local run manifest containing input hashes or filenames, model/checkpoint ID, configuration, versions, device, and run timestamp.
- Write generated data to `artifacts/projectdemo1/`, not into tracked source directories.
- Do not make the demo script write directly to PostgreSQL; normal V1 storage remains behind FastAPI and reviewed migrations.

**Likely files:**

```text
scripts/processing/run_pipeline.py
app/pipeline/
configs/
tests/integration/test_projectdemo1_pipeline.py
```

**Exit gate:** One documented command executes the validated pipeline on both videos and produces all expected local outputs or a clear failure.

## Slice 5.2: Render useful visual evidence

**Objective:** Give faculty a concise view of what each stage actually did.

Recommended outputs:

1. CAM_01 detection/tracking preview with camera-local IDs.
2. CAM_02 detection/tracking preview with camera-local IDs.
3. Contact sheet of sampled tracklet crops.
4. Cross-camera ranked candidate comparison with similarity and decision status.
5. Optional side-by-side result; do not draw a shared global ID unless the pair is verified and the decision rule accepts it.

Keep the visual distinction clear:

```text
Local track label: CAM_01 / T003
Cross-camera candidate: CAM_02 / T002 (similarity 0.xx, status MATCH/UNCERTAIN/NO_MATCH)
```

**Likely files:**

```text
scripts/demo/render_projectdemo1.py
artifacts/projectdemo1/                 # local/generated
```

**Exit gate:** All displayed IDs and scores are traceable to generated records; no unrelated camera-local track labels are presented as global identities.

## Slice 5.3: Add focused tests and run smoke validation

**Objective:** Protect the new demo code without requiring real videos or weights for ordinary unit tests.

**Required tests:**

- frame/video metadata parsing;
- box conversion and clipping;
- person-class filtering;
- per-camera tracker isolation;
- crop source linkage;
- OSNet vector shape/normalization (model-independent unit coverage plus an optional checkpoint smoke test);
- similarity ordering and thresholds;
- no forced match for an empty/weak candidate set;
- pipeline manifest/output path behavior.

Keep hardware/model-dependent tests marked as integration or manual smoke tests. Existing unit tests must remain runnable without videos, GPU, Docker, or model weights, per the SRS.

**Validation commands:**

```powershell
pytest
ruff check app scripts tests
black --check app scripts tests
python scripts/processing/run_pipeline.py --help
```

Use the actual implemented CLI flags in the final documented command. Do not claim validation passed until the commands have run successfully on the demo machine.

**Exit gate:** Focused tests and lint/format checks pass; the full smoke run is reproducible.

## Slice 5.4: Rehearse and present limitations

**Objective:** Deliver a short faculty demonstration that distinguishes working behavior from future work.

Presentation order:

1. Show the two source videos and their basic metadata.
2. Show person detections and camera-local tracking results.
3. Show the selected tracklet crops.
4. Explain pretrained OSNet preprocessing and embeddings; state that no fine-tuning was done.
5. Show actual cross-camera candidate rankings and scores.
6. State which pair is supported by known ground truth and show any uncertain/failed case.
7. Explain that storage, API search, global identity history, formal evaluation, and topology-aware features remain planned unless actually implemented and verified.

**Exit gate:** Another team member can run the demo using the same local inputs and explain the limits without relying on manual edits.

## 5. Implementation order at a glance

```text
1. Inspect both videos and confirm a same-person cross-camera example exists.
2. Verify ignored data/model paths and the Python/model environment.
3. Define frame, detection, tracklet, observation, and embedding contracts.
4. Implement YOLO detection and inspect overlays.
5. Implement isolated per-camera ByteTrack and inspect tracklets.
6. Select and trace representative crops.
7. Verify the exact OSNet checkpoint preprocessing.
8. Generate and aggregate normalized tracklet embeddings.
9. Compute camera-pair similarities and ranked candidates.
10. Apply conservative MATCH/UNCERTAIN/NO_MATCH rules; do not force assignment.
11. Orchestrate and render the local demo outputs.
12. Run tests, smoke validation, and presentation rehearsal.
```

## 6. Proposed GitHub issue slices

Create small issues in dependency order:

1. Inspect ProjectDemo1 videos and record metadata/ground-truth availability.
2. Add local ProjectDemo1 input manifest and video inspection command.
3. Define project-level frame/detection/tracklet contracts.
4. Implement YOLOv8 person detector adapter.
5. Implement camera-isolated ByteTrack adapter.
6. Build tracklets and annotated per-camera preview outputs.
7. Select traceable representative crops from tracklets.
8. Verify OSNet checkpoint and preprocessing contract.
9. Implement pretrained OSNet batch embedding extractor.
10. Aggregate observation embeddings into tracklet embeddings.
11. Implement cross-camera similarity ranking and uncertainty decisions.
12. Add local ProjectDemo1 orchestration and run manifest.
13. Render demo comparison outputs and document limitations.
14. Add tests and validate ProjectDemo1 smoke run.

Every issue should name dependencies, primary package, expected files, test evidence, output artifact, and acceptance criteria. Keep each PR focused; coordinate changes to shared types, configuration, and model dependencies.

## 7. Completion criteria for this branch

ProjectDemo1 is ready to present when:

- both local videos are readable and their metadata is recorded;
- at least one same-person appearance across cameras is verified, or the claims are narrowed accordingly;
- the configured pretrained models run on the presentation machine;
- detection and camera-local tracking outputs are inspectable;
- crops are traceable to their source frames and tracklets;
- OSNet embeddings are finite, normalized, and generated with documented preprocessing;
- candidate similarities and decisions are reproducible and shown without score manipulation;
- weak cases remain uncertain or unmatched rather than being forced into a global ID;
- focused checks pass and the complete demo command works;
- no videos, weights, crops, embeddings, private labels, or generated media are committed;
- the presentation states clearly that this branch is a limited two-video proof of concept, not completed V1.

After the faculty presentation, record feedback. Do not merge temporary shortcuts into `main` automatically. Reuse only the reviewed components that match V1 contracts through the normal issue/PR process.