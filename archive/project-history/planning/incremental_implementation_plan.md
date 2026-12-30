# V1 Incremental Implementation Plan

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Scope:** Complete offline V1 baseline and temporary demo
**Status:** Proposed execution plan for team approval  
**Primary references:** `archive/project-history/planning/scope_and_definition.md`, `archive/project-history/planning/technology_stack_and_architecture.md`, `archive/project-history/planning/repository_and_environment_setup.md`, `archive/project-history/planning/evaluation_and_definition_of_done.md`, and `archive/project-history/planning/repository_skeleton_implementation_plan.md`

## 1. Purpose

This document defines the implementation order from the first practical prerequisite, finding usable video data, through the final V1 demonstration and handoff.

The earlier plan began with repository and schema work even though the team did not yet have a dataset. That made the dependency order unclear. This version separates:

1. **Preparation work:** finding, acquiring, and validating a temporary demo dataset.
2. **Build work:** implementing the pipeline in video-processing order.
3. **Evidence work:** evaluating, demonstrating, packaging, and freezing V1.

The team should convert each phase into GitHub Issues and focused branches. A phase is complete only when its deliverables, tests, and exit gate are satisfied.

## 2. V1 objective and two dataset roles

### 2.1 Temporary demo dataset

The first implementation needs a small dataset immediately. This dataset is for proving that the repository can process real multi-camera video with the pretrained OSNet model.

It does **not** require fine-tuning.

Minimum target:

```text
2 cameras minimum; 3 preferred
2-5 minutes per camera video
3-5 anonymous people
at least one person visible in multiple cameras
full-frame recorded video, not only pre-cropped images
known camera IDs, frame rate, and video metadata
offline processing
```

Preferred target:

```text
3 fixed cameras
3-5 people
at least one person appearing in all cameras
same route recorded across cameras
different viewpoints and person scales
MP4/H.264, 1280x720 or higher, 15-30 FPS
```

This dataset is called `demo_v1`. It is used for pipeline development, debugging, and the first Streamlit demonstration. It must not be presented as evidence of broad real-world generalization.

### 2.2 Final campus dataset

The final campus dataset is a later collection and evaluation activity. It should contain multiple sessions, routes, participants, ground truth, and held-out testing as defined in the evaluation plan.

The temporary demo dataset and final campus dataset must not be confused:

| Dataset | Purpose | Fine-tuning required? |
|---|---|---:|
| `demo_v1` temporary video package | Build and demonstrate the baseline pipeline | No |
| Final campus dataset | Formal V1 domain evaluation and project claims | Not assumed; decided after baseline measurement |
| MSMT17 | Public Re-ID benchmark | No for the initial baseline |
| Market-1501 | Supporting public Re-ID benchmark | No for the initial baseline |

## 3. Runtime workflow

Every implementation phase after dataset preparation follows this runtime flow:

```text
Registered video
    ↓
Video frame and timestamp ingestion
    ↓
Person-only YOLO detection
    ↓
Independent ByteTrack processing per camera
    ↓
Camera-local tracks and finalized tracklets
    ↓
Representative full-body observations/crops
    ↓
Pretrained OSNet embedding extraction
    ↓
FastAPI ingestion into PostgreSQL + pgvector
    ↓
Cross-camera candidate search
    ↓
Appearance-based association decision
    ↓
Anonymous global identity and history
    ↓
Evaluation reports and Streamlit demonstration
```

The implementation must preserve the following identity boundary:

```text
CAM_01 / LOCAL_TRACK_007 != GLOBAL_ID_001
```

ByteTrack creates camera-local identifiers. The association and identity layers create anonymous global identifiers.

## 4. Locked V1 boundaries

### Required

- Recorded offline video from registered cameras.
- Camera, video, session, frame, and timestamp metadata.
- Person-only detection using the approved YOLOv8 implementation.
- Independent ByteTrack tracking for each camera.
- Camera-local tracklets.
- Reproducible representative person crops.
- Pretrained OSNet embeddings.
- PostgreSQL and pgvector storage/search.
- FastAPI as the normal worker-to-storage boundary.
- Explainable appearance-based cross-camera matching.
- Basic camera/time filtering, reported separately from appearance similarity.
- Anonymous global identities and history.
- Reproducible processing and evaluation commands.
- A thin Streamlit demonstration after the pipeline is validated.

### Deferred

- Learned camera topology and topology-constrained search.
- Quality-aware fusion or quality-based weighting.
- Pose, body-structure, gait, or face recognition.
- Motion/direction-aware identity scoring.
- Advanced temporal models and dynamic graph updates.
- LLM search.
- Production cloud, Kubernetes, distributed, or strict real-time deployment.
- Fine-tuning before the pretrained OSNet baseline has been measured.

## 5. Global development rules

1. Find and validate usable `demo_v1` data before real pipeline implementation begins.
2. Do not start a phase until its predecessor's exit gate passes, or record an explicit team exception.
3. Keep raw videos, private annotations, model weights, crops, embeddings, and runtime outputs outside Git.
4. Store only lightweight schemas, templates, and documentation in the repository.
5. Keep camera workers independent from PostgreSQL; use the FastAPI boundary during normal operation.
6. Keep local track IDs separate from anonymous global IDs.
7. Select thresholds using validation examples, never by repeatedly inspecting the final demo result.
8. Record model, configuration, dataset, split, threshold, software revision, and run ID for every result.
9. Keep uncertain and failed matches visible in the demo.
10. Use focused branches and reviewed pull requests for meaningful changes.
11. Prefer a small, correct, inspectable pipeline over premature optimization.
12. Do not claim formal V1 performance from the temporary demo dataset.

## 6. Phase overview

| Phase | Name | Main result |
|---:|---|---|
| 0 | Temporary demo dataset discovery | Candidate datasets compared and one selected |
| 1 | Dataset acquisition and validation | `demo_v1` videos and metadata are processable |
| 2 | Repository skeleton acceptance | Reproducible foundation is verified |
| 3 | Domain contracts and database schema | Stable records and migrations exist |
| 4 | Camera and video registration | Inputs map to cameras and sessions |
| 5 | Video ingestion | Deterministic frames and timestamps are produced |
| 6 | Person detection | Person-only detections are produced |
| 7 | Camera-local tracking | Tracks and tracklets are produced per camera |
| 8 | Representative observations | Traceable crops are produced |
| 9 | OSNet embedding baseline | Normalized embeddings are produced |
| 10 | Observation and embedding storage | Metadata and vectors are searchable |
| 11 | Cross-camera candidate search | Ranked candidates are returned |
| 12 | Baseline association | Match, uncertain, and no-match decisions are recorded |
| 13 | Global identity history | Anonymous identities link camera observations |
| 14 | End-to-end offline pipeline | One repeatable video-to-identity run works |
| 15 | Evaluation and error analysis | Metrics and limitations are documented |
| 16 | Streamlit demonstration | A team member can inspect query results |
| 17 | Packaging and reproducible deployment | Clean-machine run is repeatable |
| 18 | V1 freeze and handoff | Release and future-work boundary are complete |

## 7. Phase 0: Temporary demo dataset discovery

### Objective

Find a temporary multi-camera video dataset that can exercise detection, tracking, crop generation, pretrained OSNet embeddings, cross-camera matching, and the first demo.

This is not the final campus-data collection phase and does not require fine-tuning data.

### Dataset acceptance requirements

The selected source must provide, or allow the team to create:

- at least two camera views, preferably three;
- full-frame recorded video;
- the same person appearing in more than one camera;
- stable camera IDs or a clear way to assign them;
- readable video files and known FPS/resolution;
- enough duration to create person tracks;
- identity/correspondence information for basic demo verification;
- research/demo usage permission;
- manageable download and storage size.

Reject a candidate that has only single-camera crops, no cross-camera identity correspondence, unclear usage rights, unreadable timestamps, or no way to verify whether a match is correct.

### Candidate comparison

For every candidate, record:

- name and source URL;
- camera count and view descriptions;
- video format, resolution, FPS, and duration;
- number of people and repeated identities;
- availability of raw video versus pre-cropped images;
- timestamp and camera metadata;
- annotation/correspondence format;
- licence or access restrictions;
- expected local storage size;
- suitability for YOLO, ByteTrack, and OSNet;
- suitability for the Streamlit demo;
- limitations and missing information.

### Files to create or update

```text
docs/research/datasets/demo_dataset_candidates.md
docs/research/datasets/demo_dataset_decision.md
```

### Exit gate

The team has selected one temporary dataset, documented why it is suitable, documented its limitations, and approved its usage. If no public source is suitable, the team approves a small controlled local recording instead.

## 8. Phase 1: Dataset acquisition and validation

### Objective

Acquire the selected `demo_v1` data and prove that it can be read and traced before implementing the full pipeline.

### Recommended local layout

```text
data/
├── raw/
│   └── demo_v1/
│       └── session_001/
│           ├── CAM_01.mp4
│           ├── CAM_02.mp4
│           └── CAM_03.mp4
├── processed/
│   ├── detections/
│   ├── tracks/
│   ├── tracklets/
│   └── manifests/
├── crops/
│   └── demo_v1/
└── annotations/
    └── demo_v1/
        └── session_001/
            ├── videos.csv
            ├── routes.csv
            ├── participants.csv
            └── transitions.csv
```

All large/private contents remain local and ignored.

### Required metadata

`videos.csv` must identify each source:

```csv
video_id,session_id,camera_id,file_name,start_time,fps,width,height
VID_001,S001,CAM_01,CAM_01.mp4,10:00:00,25,1280,720
VID_002,S001,CAM_02,CAM_02.mp4,10:00:00,25,1280,720
VID_003,S001,CAM_03,CAM_03.mp4,10:00:00,25,1280,720
```

`routes.csv` and `transitions.csv` should record which anonymous person appears in which camera and the expected order. Participant names must not be stored.

### Validation checks

- Open every video with OpenCV.
- Record frame count, FPS, duration, width, and height.
- Confirm each file maps to one camera and one session.
- Confirm timestamps are monotonic or derivable from frame index and FPS.
- Confirm at least one person appears in multiple cameras.
- Confirm the dataset can be copied to another team member's machine.
- Confirm no raw video or private data is staged for Git.

### Files to create or update

```text
docs/guides/dataset_setup.md
data/README.md
scripts/data/prepare_dataset.py
scripts/data/validate_dataset.py
data/annotations/demo_v1/session_001/*.csv   # local only where sensitive
```

### Exit gate

The selected videos open successfully, have validated metadata, and can be traced to camera/session records. A small dataset validation command produces a clear pass/fail result.

## 9. Phase 2: Repository skeleton and environment acceptance

### Objective

Verify that the current repository foundation can support parallel feature development and the selected dataset.

### Work

- Run the acceptance sequence in `repository_skeleton_implementation_plan.md`.
- Verify Python 3.11, virtual environment, dependencies, Docker Compose, PostgreSQL, pgvector, FastAPI, Alembic, Pytest, Ruff, and Black.
- Confirm the root README and development guide work from a clean checkout.
- Confirm model weights and local data roots are configured without committing private paths.
- Confirm the selected `demo_v1` dataset remains outside Git.

### Files and areas

```text
README.md
docs/guides/development_setup.md
.gitignore
.env.example
requirements.txt
requirements-dev.txt
docker-compose.yml
configs/
```

### Tests

```text
python scripts/setup/check_environment.py
pytest
ruff check .
black --check .
docker compose config
```

### Exit gate

A new team member can clone the repository, configure the environment, run foundation checks, start base services, and understand where the dataset and assigned implementation work belong.

## 10. Phase 3: Domain contracts and database schema

### Objective

Define the stable records passed through the runtime workflow before connecting real processing components.

### Domain records

Define project-level representations for:

```text
Camera, VideoSource, ProcessingSession, FrameTimestamp,
BoundingBox, Detection, LocalTrack, Tracklet, Observation,
Embedding, MatchCandidate, AssociationDecision,
GlobalIdentity, IdentityHistoryEvent, EvaluationRun
```

### Database entities

Create reviewed SQLAlchemy models and Alembic migrations for:

```text
cameras
videos
processing_sessions
tracklets
observations
embeddings
global_identities
identity_links
cross_camera_matches
evaluation_runs
```

Embedding records must include model name, model version, dimension, preprocessing version, normalization status, and vector data. The schema must allow later model comparison without overwriting OSNet records.

### Tests and files

```text
app/core/
app/storage/
app/api/schemas/
alembic/versions/
tests/unit/
tests/integration/
docs/architecture/data_model.md
```

Test migration from an empty database, representative insert/read chains, foreign-key constraints, serialization, and invalid references.

### Exit gate

A synthetic camera-to-embedding-to-identity chain can be stored and read back without ambiguity.

## 11. Phase 4: Camera and video registration

### Objective

Connect the validated dataset package to the application through explicit camera, video, and session records.

### Work

Register:

```text
camera_id
video_id
session_id
file_path or configured relative path
FPS and resolution
recording start time
timestamp source
dataset name and split
```

The committed camera configuration must contain safe metadata only. Machine-specific paths belong in local configuration or environment variables.

Example mapping:

```text
CAM_01 → data/raw/demo_v1/session_001/CAM_01.mp4
CAM_02 → data/raw/demo_v1/session_001/CAM_02.mp4
CAM_03 → data/raw/demo_v1/session_001/CAM_03.mp4
```

### Files and tests

```text
configs/cameras.yaml
scripts/data/register_sources.py
app/core/
app/storage/
tests/unit/test_camera_registry.py
```

Test unique camera IDs, valid source paths, session linkage, and missing metadata errors.

### Exit gate

Every demo video has one valid camera, session, and source record.

## 12. Phase 5: Video ingestion

### Objective

Produce deterministic frames with complete source metadata.

### Runtime contract

```text
VideoSource → Frame
```

Each frame must contain:

```text
video_id
camera_id
session_id
frame_number
timestamp
image/frame data
timestamp_source
```

### Work

1. Open each registered video.
2. Read frame number and source FPS.
3. Derive timestamps when source timestamps are unavailable.
4. Reject or report invalid files explicitly.
5. Preserve camera and session identity.
6. Do not modify raw videos.
7. Produce a manifest with frame counts and duration.

### Files and tests

```text
app/pipeline/ingestion.py
app/core/domain.py
scripts/processing/inspect_video.py
tests/unit/test_video_ingestion.py
tests/fixtures/videos/
docs/architecture/data_flow.md
```

Test known frame count/FPS, timestamp monotonicity, camera mapping, missing files, and repeated-run determinism.

### Exit gate

Every processed frame can be traced to a source video, camera, session, frame number, and timestamp.

## 13. Phase 6: Person detection

### Objective

Run person-only YOLO detection on ingested frames without exposing Ultralytics-specific objects to the rest of the application.

### Runtime contract

```text
Frame → list[Detection]
```

Each detection contains:

```text
frame_number
timestamp
camera_id
bounding_box
confidence
class_id
```

### Work

- Load the configured YOLOv8 checkpoint through a detector interface.
- Keep weights outside Git.
- Filter to the person class.
- Validate bounding boxes and confidence values.
- Make image size, device, confidence, and IoU configurable.
- Save optional rendered debug frames and machine-readable detection output.

### Files and tests

```text
app/detection/
configs/models.yaml
scripts/processing/run_detection.py
scripts/evaluation/evaluate_detection.py
tests/unit/test_detector.py
artifacts/detection/   # local/generated
```

Test class filtering, box validation, metadata preservation, and a small real-video smoke run where the model is available.

### Exit gate

The detector produces inspectable person detections for the selected demo videos.

## 14. Phase 7: Camera-local tracking and tracklets

### Objective

Convert detections into local tracks independently for each camera.

### Runtime contract

```text
camera-specific detections → camera-specific tracker → local tracks
```

The orchestration must create one ByteTrack state per camera:

```text
CAM_01 detections → CAM_01 tracker
CAM_02 detections → CAM_02 tracker
CAM_03 detections → CAM_03 tracker
```

Tracklets must record:

```text
tracklet_id
camera_id
local_track_id
source_video_id
start/end frame
start/end timestamp
detection references
```

### Files and tests

```text
app/tracking/
scripts/processing/run_tracking.py
scripts/evaluation/evaluate_tracking.py
tests/unit/test_tracker.py
tests/integration/test_multi_camera_tracking.py
artifacts/tracking/   # local/generated
```

Test synthetic sequences, camera isolation, track boundaries, short gaps, and repeated-run behavior. A local track ID must never be used as a global person ID.

### Exit gate

Each demo camera produces inspectable local tracks and finalized tracklets.

## 15. Phase 8: Tracklet finalization and representative observations

### Objective

Select a small, reproducible set of full-body crops from each tracklet.

### Initial V1 selection rule

Use only simple approved rules:

- minimum track length;
- valid bounding-box dimensions;
- crop bounds inside the source frame;
- fixed frame spacing or fixed count across track duration;
- rejection of empty or invalid crops.

Do not add quality-aware fusion, blur scoring, pose scoring, or learned selection in V1.

Each observation records:

```text
observation_id
tracklet_id
camera_id
session_id
source_video_id
frame_number
timestamp
bounding_box
crop_path
source_frame_reference
selection_rule_version
```

### Files and tests

```text
app/pipeline/observations.py
scripts/processing/extract_observations.py
tests/unit/test_observation_selection.py
notebooks/01_detection/ or notebooks/02_tracking/  # inspection only
data/crops/  # local/generated
```

Test crop validity, tracklet linkage, timestamp preservation, deterministic sampling, and reproducibility from identical tracklet output.

### Exit gate

Every selected crop can be traced to its source frame, tracklet, camera, and timestamp.

## 16. Phase 9: Pretrained OSNet embedding baseline

### Objective

Generate normalized full-body embeddings from the representative crops without fine-tuning.

### Runtime contract

```text
Observation crop → preprocessing → pretrained OSNet → normalized embedding
```

Record:

```text
embedding_id
observation_id
model_name=osnet
model_version/checkpoint
preprocessing_version
embedding_dimension
normalized=true
```

### Work

- Select and document the OSNet implementation and checkpoint.
- Implement CPU/GPU device selection.
- Implement deterministic resize and normalization.
- Add batch inference for offline processing.
- Keep model weights outside Git.
- Produce an embedding manifest outside Git.
- Confirm embedding dimension and vector normalization.

No fine-tuning is required for `demo_v1`. Fine-tuning is a separate future decision after the pretrained baseline is measured.

### Files and tests

```text
app/reid/
configs/models.yaml
scripts/processing/generate_embeddings.py
tests/unit/test_osnet_adapter.py
notebooks/03_reid/
artifacts/reid/   # local/generated
```

Test deterministic fixture inference, expected dimensions, normalization, missing crop errors, and a small real-crop smoke run.

### Exit gate

The repository generates valid, normalized OSNet embeddings for the demo observations.

## 17. Phase 10: Observation and embedding storage

### Objective

Persist metadata and vectors through FastAPI and make them searchable in PostgreSQL + pgvector.

### Work

- Implement storage repositories behind clear interfaces.
- Validate camera, tracklet, observation, model, and vector metadata.
- Add observation and embedding ingestion request/response schemas.
- Store normalized vectors in pgvector.
- Support idempotent ingestion using processing-session/run identifiers.
- Start with exact/small-dataset search for correctness; defer ANN index tuning.

Initial endpoints should cover:

```text
health
camera/session metadata
tracklet ingestion
observation ingestion
embedding ingestion
vector search
identity history read path placeholder
```

### Files and tests

```text
app/storage/
app/api/
alembic/versions/
tests/integration/test_pgvector_search.py
docs/architecture/api_contracts.md
```

Test known-vector ordering, camera/time filters, same-tracklet exclusion, repeated ingestion, dimension mismatch, and explicit errors.

### Exit gate

A known demo embedding can be inserted through FastAPI, retrieved with metadata, and matched against known vectors with expected ordering.

## 18. Phase 11: Cross-camera candidate search

### Objective

Retrieve ranked observations from other cameras without assigning identities yet.

### Runtime contract

```text
query observation
→ normalized embedding
→ pgvector search
→ exclude same camera/tracklet as required
→ camera/time filters
→ ranked MatchCandidate list
```

Each candidate contains:

```text
observation_id
camera_id
tracklet_id
timestamp
similarity_score
```

The search layer must remain separate from the association decision so the team can inspect retrieval quality independently.

### Files and tests

```text
app/association/search.py
app/storage/vector_repository.py
scripts/processing/search_candidates.py
tests/unit/test_candidate_search.py
notebooks/04_association/
```

### Exit gate

A query from one camera returns ranked candidates from the other cameras, with correct metadata and no accidental same-tracklet result.

## 19. Phase 12: Baseline cross-camera association

### Objective

Convert candidates into explainable `MATCH`, `UNCERTAIN`, or `NO_MATCH` decisions.

### Decision inputs

- appearance similarity;
- configured threshold selected on validation examples;
- approved basic camera/time checks;
- candidate metadata and configuration version.

Keep these evidence fields separate:

```text
raw_appearance_similarity
camera_filter_result
time_filter_result
final_decision
threshold_version
```

Do not use topology, quality, pose, motion, or learned fusion.

### Files and tests

```text
app/association/
scripts/evaluation/select_association_threshold.py
scripts/evaluation/evaluate_association.py
tests/unit/test_association.py
docs/architecture/association_contract.md
```

Build a small labelled same-person/different-person tracklet-pair set from `demo_v1`. Report correct, incorrect, missed, and uncertain results.

### Exit gate

The threshold is recorded from validation examples, and association decisions are auditable without deferred research features.

## 20. Phase 13: Anonymous global identity and history

### Objective

Create coherent anonymous identities from accepted cross-camera associations.

### Work

- Create a new identity when no candidate passes the approved rule.
- Link accepted observations and tracklets to an identity.
- Store confidence and evidence.
- Preserve camera and timestamp history.
- Keep uncertain observations visible without forcing a confirmed link.
- Make identical ordered input produce deterministic assignments.
- Prevent different-person fixture observations from merging.

### Files and tests

```text
app/identity/
scripts/processing/assign_identities.py
tests/unit/test_identity_assignment.py
tests/integration/test_identity_history.py
docs/architecture/identity_history.md
```

### Exit gate

Synthetic fixtures and the temporary demo produce expected anonymous identity groupings without invalid cross-person merges.

## 21. Phase 14: End-to-end offline pipeline

### Objective

Connect all validated stages into one repeatable command.

### Execution order

1. Load registered `demo_v1` camera/video inputs.
2. Create a processing session and run manifest.
3. Process each camera independently.
4. Read frames and preserve metadata.
5. Run person detection.
6. Run camera-local ByteTrack.
7. Finalize tracklets.
8. Select representative observations.
9. Generate pretrained OSNet embeddings.
10. Ingest metadata and vectors through FastAPI.
11. Retrieve cross-camera candidates.
12. Apply the baseline association decision.
13. Assign anonymous global identities.
14. Store identity history and audit evidence.
15. Write intermediate artifact references and summaries.

The team must choose and document either chronological association or batch association. The same choice must be used during evaluation.

### Files and tests

```text
app/pipeline/
scripts/processing/run_v1_pipeline.py
tests/integration/test_end_to_end_demo.py
artifacts/runs/   # local/generated
docs/guides/implementation_roadmap.md
```

Test a small multi-camera run, partial input behavior, rerun isolation/idempotency, API boundary usage, and full synthetic flow.

### Exit gate

At least two, preferably three, registered videos can be processed from raw frames to anonymous identity history without manual database edits or identity relabelling.

## 22. Phase 15: Evaluation and error analysis

### Objective

Produce honest evidence for the temporary demo and later formal V1 evaluation.

### Temporary demo evaluation

At minimum report:

- processed videos and frames;
- detection count;
- track and tracklet count;
- observation and embedding count;
- cross-camera query count;
- correct, incorrect, missed, and uncertain matches;
- identity history examples;
- representative successes and failures.

Do not present these small-demo results as broad performance claims.

### Formal V1 evaluation preparation

Implement the evaluation structure in `evaluation_and_definition_of_done.md` for later datasets:

- detection precision, recall, and AP50;
- tracking IDF1, MOTA, ID switches, and fragmentation;
- MSMT17 and Market-1501 Rank-1, Rank-5, and mAP;
- campus retrieval and association metrics;
- identity purity, completeness, consistency, and end-to-end F1;
- per-camera and per-camera-pair failures.

Every run must save dataset/split, model/checkpoint, configuration, threshold, camera set, software revision, and a unique run ID.

### Files and tests

```text
scripts/evaluation/
tests/unit/test_metrics.py
docs/research/findings/demo_v1_results.md
artifacts/evaluation/   # local/generated
```

### Exit gate

The team has a reproducible report showing what worked, what failed, and which results belong only to the temporary demo.

## 23. Phase 16: Streamlit demonstration

### Objective

Provide a thin UI over the validated FastAPI services.

### Required display

- query crop;
- query camera and timestamp;
- ranked cross-camera matches;
- representative crops;
- camera IDs and timestamps;
- similarity score and final decision;
- anonymous global identity;
- identity history timeline;
- uncertain and failed results.

The UI must not implement database writes, matching rules, or identity assignment. It calls FastAPI only.

### Files and tests

```text
app/ui/
tests/unit/test_ui_client.py
docs/guides/demo_runbook.md
```

### Exit gate

A non-implementing team member can run the documented demo using `demo_v1` and inspect the correct metadata, matches, scores, and identity history without manual data edits.

## 24. Phase 17: Packaging and reproducible deployment

### Objective

Make the temporary demo and validated V1 pipeline repeatable on another team member's machine.

### Work

- Document dataset placement and validation.
- Document model-weight acquisition and expected paths.
- Apply Alembic migrations from a clean database.
- Start PostgreSQL/pgvector, backend, and UI services.
- Keep the ML worker native initially unless container validation succeeds.
- Document environment variables without secrets.
- Document processing, evaluation, and demo commands.
- Export database metadata and reports when required.

Recommended modes:

```text
Native Python ML worker + Docker PostgreSQL/backend/UI
or
Validated Docker Compose application services
```

### Files and tests

```text
docs/guides/development_setup.md
docs/guides/dataset_setup.md
docs/guides/demo_runbook.md
docker-compose.yml
scripts/setup/
```

Run from a clean checkout, verify services, process the same `demo_v1` inputs, and confirm that no manual database edits are required.

### Exit gate

Two team members, including one who did not implement the demo path, can reproduce the run from the documented instructions.

## 25. Phase 18: V1 freeze and handoff

### Objective

Declare the V1 baseline complete only when implementation, evidence, documentation, and limitations are visible.

### Work

- Freeze model/checkpoint, preprocessing, detector and tracker configuration, crop rule, association threshold, camera set, and software revision.
- Tag the release candidate and final V1 release when approved.
- Store or reference final reports and machine-readable results.
- Document known limitations and failed cases.
- Confirm that no topology, quality-aware, pose, motion, or dynamic-graph capability is claimed for V1.
- Separate temporary demo results from final campus evaluation results.
- Create the V2/V3 future-work backlog.

### Final V1 completion gate

V1 is complete only when:

1. The offline multi-camera pipeline runs end to end.
2. Each module has tests or evaluation evidence.
3. The dataset setup and processing commands are reproducible.
4. The final evaluation protocol and split are documented.
5. The demo runs without manual identity correction.
6. Uncertain and failed matches remain visible.
7. Setup, configuration, evaluation, limitation, and demo documentation exists.
8. The release clearly separates baseline V1 behavior from future research extensions.

## 26. GitHub Issue breakdown

Create issues in this order:

### Dataset gate

- Find and compare temporary multi-camera demo datasets.
- Approve `demo_v1` dataset and document licence/access.
- Acquire and validate demo videos and metadata.

### Foundation and contracts

- Accept the repository skeleton on the target machine.
- Define V1 domain contracts.
- Implement SQLAlchemy models and Alembic migrations.
- Define camera, video, session, timestamp, and configuration conventions.

### Video pipeline

- Implement camera/video registration.
- Implement deterministic video ingestion.
- Implement YOLOv8 detector adapter.
- Implement ByteTrack adapter and tracklet persistence.
- Implement representative observation selection and crop generation.

### Re-ID and storage

- Implement pretrained OSNet adapter.
- Implement observation and embedding ingestion endpoints.
- Implement pgvector storage and exact search.

### Association and identity

- Implement cross-camera candidate retrieval.
- Select and freeze the baseline association threshold.
- Implement baseline association decisions.
- Implement anonymous identity registry and history.

### Integration and evidence

- Implement the end-to-end offline command.
- Implement run manifests and reproducibility metadata.
- Implement temporary demo metrics and error reports.
- Implement formal evaluation metrics for later datasets.

### Demo and release

- Implement Streamlit query and history flow.
- Prepare the demo runbook.
- Validate clean-environment reproduction.
- Prepare V1 report, limitations, and release tag.

Every issue must state:

- scope and non-goals;
- dependencies and predecessor phase;
- input/output contract;
- expected files/modules;
- tests or evaluation evidence;
- documentation updates;
- acceptance criteria.

## 27. Parallel work rules

Parallel work is allowed only after the relevant contracts are stable:

- Dataset candidate research can run alongside repository foundation checks.
- Domain contracts and dataset metadata templates can proceed in parallel.
- Detector and tracker implementation may proceed in parallel after frame/detection contracts are approved.
- OSNet adapter work may proceed alongside video ingestion once the observation contract is fixed.
- Storage API work may proceed alongside local model adapter work after domain schemas are approved.
- Candidate search must wait for stored embeddings.
- Association must wait for candidate search and labelled validation examples.
- Identity history must wait for association decisions.
- Streamlit must wait for stable API responses and a validated end-to-end result.
- Final evaluation must wait for the frozen pipeline and approved data split.

Changes requiring coordination include domain models, Alembic migrations, API schemas, dependency files, Docker Compose, configuration keys, and evaluation semantics.

## 28. V1 release artifacts

The release should contain or reference:

- source code and tests;
- configuration templates;
- Alembic migrations;
- Dockerfiles and Compose configuration;
- dataset setup and placement instructions;
- model acquisition instructions;
- processing, evaluation, and demo commands;
- machine-readable metrics;
- human-readable reports;
- error samples and known limitations;
- demo evidence and runbook;
- V2/V3 future-work boundary.

It must not contain:

- raw CCTV videos;
- private participant data;
- model weights;
- secrets;
- generated project-scale embeddings;
- undocumented manual identity corrections;
- unreviewed experiment claims.

## 29. Final principle

The project is not complete when a script merely runs. A phase is complete when its output is implemented, traceable, tested, documented, and usable by the next phase.

The first practical milestone is therefore not OSNet, PostgreSQL, or Streamlit. It is:

> **Find and validate a small multi-camera demo dataset that the repository can process from raw video to anonymous cross-camera identity history.**

Once that gate passes, the remaining implementation can proceed in the same order as the actual video workflow.
