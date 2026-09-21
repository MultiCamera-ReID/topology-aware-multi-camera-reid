# V1 Incremental Implementation Plan

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Scope:** Complete V1 baseline after repository skeleton completion  
**Status:** Proposed execution plan for team approval  
**Primary references:** `docs/planning/01_scope_and_v1_definition.md`, `docs/planning/03_technology_stack_and_architecture.md`, `docs/planning/04_repository_and_environment_setup.md`, `docs/planning/05_evaluation_and_definition_of_done.md`, and `docs/planning/06_repository_skeleton_implementation_plan.md`

## 1. Purpose

This document defines the incremental implementation plan that begins after the repository skeleton has passed its foundation acceptance checks and continues until the V1 system is validated, packaged, and reproducibly deployed for the final offline demonstration.

The plan is intentionally organized around dependency order and measurable exit gates. Each phase produces a usable artifact that can be reviewed, tested, and used by the next phase. The team should convert each phase into GitHub Issues and smaller feature branches rather than implementing the entire V1 system in one branch.

## 2. V1 Target

V1 is a complete offline multi-camera person Re-ID baseline:

```text
Recorded multi-camera video
        ↓
Camera metadata and timestamps
        ↓
Person detection
        ↓
Camera-local tracking
        ↓
Tracklets
        ↓
Representative observations/crops
        ↓
OSNet embeddings
        ↓
PostgreSQL + pgvector storage
        ↓
Appearance-based cross-camera matching
        ↓
Anonymous global identities
        ↓
Basic camera/timestamp history
        ↓
FastAPI query boundary
        ↓
Streamlit demonstration
```

The V1 system prioritizes correctness, traceability, reproducibility, and measurable performance over strict real-time throughput.

## 3. V1 Boundary

### Required in V1

- Recorded video from multiple registered cameras.
- Camera identifiers and source timestamps.
- Person-only detection using the approved YOLO-family implementation.
- Independent ByteTrack-based tracking per camera.
- Camera-local tracklets.
- Representative full-body observations/crops.
- Pretrained OSNet embeddings, with fine-tuning considered only after the pretrained baseline is measured.
- Normalized embedding storage and similarity search using PostgreSQL plus pgvector.
- Explainable appearance-based cross-camera association.
- Basic camera/time plausibility filtering, reported separately from appearance similarity.
- Anonymous global identities and identity history.
- Reproducible evaluation scripts and reports.
- FastAPI endpoints for ingestion, search, matches, and identity history.
- Streamlit demonstration built after the pipeline is validated.
- Docker-based reproducible application deployment for PostgreSQL, backend, and UI.

### Explicitly deferred

- Learned camera topology.
- Topology-constrained candidate generation or search.
- Quality-aware identity fusion.
- Pose/body-structure matching.
- Motion and direction-aware identity scoring.
- Advanced temporal models.
- Dynamic graph updates.
- Face recognition or named-person identification.
- LLM search.
- Production cloud deployment, Kubernetes, and distributed processing.
- Strict real-time throughput as a V1 acceptance requirement.

## 4. Global Execution Rules

1. Do not start a phase until its predecessor's exit gate passes or the team records an explicit exception.
2. Keep raw videos, private annotations, model weights, generated crops, embeddings, and runtime outputs outside Git.
3. Keep all shared database changes in reviewed Alembic migrations.
4. Keep camera workers independent from the database; use the FastAPI boundary during normal operation.
5. Keep local track IDs separate from anonymous global IDs.
6. Use validation data for thresholds and configuration choices; protect the final test split.
7. Record model, configuration, dataset split, software revision, and threshold values for every run.
8. Make each phase independently testable with unit tests, integration tests, fixtures, or evaluation reports.
9. Do not hide uncertain or failed matches in the final demo.
10. Use feature branches and reviewed pull requests for every meaningful change.

## 5. Phase Overview

| Phase | Name | Main result |
|---:|---|---|
| 0 | Skeleton handoff and team planning | Runnable foundation and approved work breakdown |
| 1 | Domain contracts and database schema | Stable metadata model and migration-backed storage |
| 2 | Dataset and camera foundation | Reproducible input package and annotation protocol |
| 3 | Video ingestion | Camera-aware, timestamp-preserving frame source |
| 4 | Detection baseline | Person detections with debug output and metrics |
| 5 | Camera-local tracking | ByteTrack tracks and measurable tracklets |
| 6 | Observations and crops | Traceable representative observations |
| 7 | OSNet embedding baseline | Normalized embeddings and public/campus retrieval baseline |
| 8 | Vector search and API ingestion | Stored observations and searchable embeddings |
| 9 | Cross-camera association | Explainable candidate matching and thresholds |
| 10 | Global identity history | Consistent anonymous identity assignments |
| 11 | End-to-end offline pipeline | Multi-camera V1 processing run |
| 12 | Evaluation and error analysis | Frozen metrics, reports, and ablations |
| 13 | Streamlit demonstration | Usable query and identity-history demo |
| 14 | Packaging and reproducible deployment | Clean-environment V1 release candidate |
| 15 | V1 freeze and handoff | Final release, documentation, and future-work boundary |

## 6. Phase 0: Skeleton Handoff and Team Planning

### Objective

Confirm that the repository foundation is actually ready for parallel implementation and convert the remaining V1 work into reviewed issues.

### Work

- Run the complete acceptance sequence from `06_repository_skeleton_implementation_plan.md`.
- Confirm Python 3.11, Docker, PostgreSQL, pgvector, FastAPI, Alembic, Pytest, Ruff, and Black readiness.
- Confirm the root README and development guide work from a clean checkout.
- Review the V1 scope and non-goals with the full team.
- Create milestones for foundation, data, perception, Re-ID, association, evaluation, demo, and release.
- Create issues for each feature with input/output contracts, tests, and acceptance criteria.
- Assign ownership while retaining cross-review responsibility.

### Deliverables

- Merged skeleton PR.
- GitHub milestone and issue breakdown.
- Agreed team ownership and review assignments.
- Confirmed local run commands.

### Exit gate

A new team member can clone the repository, set up the environment, run unit checks, start the base services, and understand where their assigned work belongs.

## 7. Phase 1: Domain Contracts and Database Schema

### Objective

Define the stable data contracts that allow independent work on perception, storage, association, and evaluation.

### Work

Define project-level representations for:

- Camera.
- Video source.
- Processing session.
- Frame timestamp.
- Bounding box.
- Detection.
- Local track.
- Tracklet.
- Observation.
- Embedding.
- Match candidate.
- Association decision.
- Global identity.
- Identity history event.
- Evaluation run.

Create reviewed SQLAlchemy models and Alembic migrations for the V1 storage entities:

- `cameras`
- `videos`
- `processing_sessions`
- `tracklets`
- `observations`
- `embeddings`
- `global_identities`
- `identity_links`
- `cross_camera_matches`
- `evaluation_runs`

Embedding records must include model name, model version, dimension, normalization status, and vector data. The schema must allow future model comparison without overwriting OSNet records.

Define timestamp, bounding-box, camera-ID, and session-ID conventions. Define foreign-key and uniqueness rules before writing ingestion code.

### Tests

- Unit tests for serialization and validation.
- Migration upgrade from an empty database.
- Migration downgrade or documented downgrade policy.
- Insert/read tests for representative records.
- Constraint tests for invalid camera, tracklet, and observation references.

### Deliverables

- Domain model documentation.
- SQLAlchemy models.
- Alembic migrations.
- API-neutral schemas.
- Storage integration tests.

### Exit gate

The database can persist a complete synthetic observation chain from camera to embedding and identity link, and the same records can be read back without ambiguity.

## 8. Phase 2: Dataset and Camera Foundation

### Objective

Prepare the input and ground truth needed for development, validation, and final testing without leakage.

### Work

Define the campus recording protocol:

- Prototype camera count, targeting approximately three to four fixed cameras.
- Camera IDs and safe metadata.
- Session identifiers.
- Participant IDs for ground truth only.
- Route definitions.
- Entry and exit timestamps.
- Expected cross-camera transitions.
- Normal, lighting-change, direction-change, occlusion, stopping, and low-quality scenarios where feasible.

Separate campus recordings into:

```text
Development/training
Validation/threshold selection
Held-out final test
```

Document the rule that final-test data cannot be used for training, threshold selection, or manual identity correction.

Document public dataset access and official protocols for MSMT17 and Market-1501. Verify licensing/access conditions before downloading or distributing anything.

Define annotation schemas for:

- Detection boxes.
- Track evaluation.
- Participant/camera/session identity.
- Entry/exit times.
- Tracklet-pair same/different labels.
- Expected cross-camera routes.

### Deliverables

- Dataset setup guide.
- Camera registry template.
- Campus recording protocol.
- Annotation schema and examples.
- Split manifest format.
- Dataset validation command or script.

### Exit gate

At least one development sample and one validation sample can be loaded with camera, session, timestamp, and ground-truth metadata. The final test package is separately identified and protected.

## 9. Phase 3: Video Ingestion

### Objective

Create a deterministic offline input layer that preserves source identity and time metadata.

### Work

Implement an input adapter for recorded video that:

- Opens supported video files.
- Reads frame number and source FPS.
- Maps each source to a registered camera.
- Associates the source with a processing session.
- Produces deterministic frame timestamps.
- Handles missing or invalid metadata explicitly.
- Reports frame-count and duration information.
- Does not modify raw video files.

Define behavior for source timestamps:

- Use recorded timestamps where available.
- Otherwise derive timestamps from session start time and frame index/FPS.
- Record the timestamp source and assumptions.
- Do not silently mix local time zones or timestamp formats.

### Tests

- Fixture video loading.
- Known frame count and FPS.
- Camera mapping validation.
- Timestamp monotonicity.
- Missing-file and invalid-metadata errors.
- Repeated run determinism.

### Deliverables

- Video-source adapter.
- Camera/session mapping validation.
- Input metadata manifest.
- Ingestion unit and integration tests.

### Exit gate

Every processed frame can be traced to a source video, camera ID, session ID, frame number, and timestamp.

## 10. Phase 4: Person Detection Baseline

### Objective

Add person-only detection without coupling the rest of the system to Ultralytics-specific objects.

### Work

- Select and document the initial YOLOv8 checkpoint/configuration.
- Implement model loading behind a detector interface.
- Filter to the person class only.
- Return project-level detection objects.
- Record confidence and bounding-box coordinates.
- Define image-size, device, confidence, and IoU settings in configuration.
- Add batch/frame processing support for offline videos.
- Produce optional rendered debug frames with detection boxes.
- Keep model weights outside Git and document their expected location.

Tune the operating confidence threshold using development/validation data only.

### Tests and evaluation

- Detector interface tests using mocked model output.
- Bounding-box validation tests.
- Person-class filtering tests.
- Deterministic fixture inference where hardware permits.
- Campus detection precision, recall, and AP50 evaluation.
- Per-camera detection report.

### Deliverables

- Detector adapter.
- Detection configuration.
- Saved detection output format.
- Debug rendering command.
- Initial detection report.

### Exit gate

The detector produces traceable person detections on representative camera footage, and the selected operating point is recorded. The proposed final targets are evaluated, but not silently claimed as passed until held-out testing.

## 11. Phase 5: Camera-Local Tracking and Tracklets

### Objective

Convert per-camera detections into camera-scoped local tracks and explicit tracklets.

### Work

- Integrate ByteTrack behind a project-level tracker interface.
- Create one tracker state per camera.
- Ensure local track IDs cannot collide across cameras without camera context.
- Handle normal short detection gaps according to configured tracker behavior.
- Start and terminate tracklets explicitly.
- Record start/end timestamps, frame bounds, camera ID, local track ID, and source video.
- Preserve detection-to-track associations.
- Render track IDs for debugging.
- Define minimum track length and termination rules through configuration.

A local track ID must never be treated as a global person ID.

### Tests and evaluation

- Synthetic detection sequence tests.
- Multi-camera isolation tests.
- Tracklet boundary tests.
- Short-gap continuity tests.
- Repeated-run determinism tests.
- MOT-style evaluation with documented IoU matching threshold.
- IDF1, MOTA, ID switches, and fragmentation reports per camera.

### Deliverables

- ByteTrack adapter.
- Tracklet builder.
- Tracklet persistence path.
- Rendered tracking overlays.
- Tracking report.

### Exit gate

A recorded clip produces camera-local tracklets whose boundaries, IDs, and observations are inspectable, and the tracker can be evaluated using the approved protocol.

## 12. Phase 6: Representative Observations and Crops

### Objective

Select a small, reproducible set of useful full-body observations from each tracklet.

### Work

Define and implement the initial selection rule using only V1-approved information, such as:

- minimum track length;
- valid bounding-box dimensions;
- frame spacing;
- crop bounds within the source frame;
- representative sampling across the track duration.

Do not make quality-aware fusion part of this phase. Basic rejection of unusable files, empty boxes, or invalid crops is allowed.

For every saved observation, record:

- observation ID;
- tracklet ID;
- camera ID;
- session/video ID;
- frame number;
- timestamp;
- bounding box;
- crop path;
- source frame reference;
- selection rule/version.

Keep crops outside Git and make their paths portable through configured roots rather than absolute machine-specific paths.

### Tests

- Crop bounds and image validity.
- Tracklet-to-observation linkage.
- Timestamp preservation.
- Sampling determinism.
- No duplicate observation IDs.
- Reproducibility from the same intermediate tracklet output.

### Deliverables

- Observation selector.
- Crop writer.
- Observation manifest.
- Crop inspection notebook or command.

### Exit gate

Every representative crop is reproducible and traceable to its source frame and tracklet, and the selection rule is documented and versioned.

## 13. Phase 7: OSNet Embedding Baseline

### Objective

Generate normalized full-body Re-ID embeddings behind a model-independent interface.

### Work

- Select and document the OSNet checkpoint and implementation.
- Implement preprocessing and resize/normalization settings.
- Implement CPU and GPU device selection.
- Generate embeddings for representative crops.
- Normalize vectors consistently.
- Record model name, version/checkpoint identifier, preprocessing version, dimension, and normalization state.
- Avoid loading weights during unrelated backend imports.
- Add batch inference for offline processing.
- Save intermediate embedding manifests outside Git where appropriate.

Run the pretrained baseline before any campus fine-tuning. If fine-tuning is later approved, keep train, validation, and held-out test artifacts separate and compare with the same evaluation protocol.

### Evaluation

- Embedding dimension and normalization checks.
- Deterministic fixture inference.
- MSMT17 official query/gallery evaluation.
- Market-1501 official query/gallery evaluation.
- Campus development/validation cross-camera retrieval.
- Rank-1, Rank-5, and mAP.

### Deliverables

- OSNet adapter.
- Re-ID preprocessing configuration.
- Embedding generation command.
- Public benchmark report.
- Campus baseline report.

### Exit gate

The team has a measured pretrained OSNet baseline and a known embedding contract. No fine-tuning or alternative model is treated as necessary until this baseline is reproducible and analyzed.

## 14. Phase 8: Vector Storage and API Ingestion

### Objective

Persist observations and embeddings through the central FastAPI boundary and make them searchable in pgvector.

### Work

- Add domain schema migrations if not completed in Phase 1.
- Implement storage repositories behind clear interfaces.
- Implement observation and embedding ingestion schemas.
- Validate camera, tracklet, model, dimension, and vector metadata.
- Store normalized embeddings in pgvector.
- Add similarity search with top-k support.
- Add camera and timestamp filters.
- Add same-tracklet exclusion support for cross-camera retrieval.
- Select an ANN index only after the initial dataset and query behavior are known; retain exact/small-dataset behavior for correctness testing.
- Add idempotency behavior for repeated ingestion runs.

Required initial endpoints should cover:

- health;
- camera and session metadata;
- tracklet ingestion;
- observation ingestion;
- embedding ingestion;
- vector search;
- identity history retrieval placeholder or read path once identities exist.

### Tests

- API request/response validation.
- Storage repository unit tests.
- PostgreSQL + pgvector integration tests with known vectors.
- Camera/time filter tests.
- Same-camera and same-tracklet exclusion tests.
- Repeated ingestion/idempotency tests.
- Error handling for dimension/model mismatch.

### Deliverables

- Searchable observation store.
- FastAPI ingestion endpoints.
- pgvector repository.
- Integration test suite.
- API documentation.

### Exit gate

A known embedding can be inserted through FastAPI, retrieved with expected metadata, and matched against known vectors with correct ordering and filters.

## 15. Phase 9: Baseline Cross-Camera Association

### Objective

Implement a simple, explainable appearance-based association service.

### Work

For each new observation or finalized tracklet:

1. Search candidate observations using its normalized embedding.
2. Exclude same-camera/same-tracklet candidates according to the evaluation protocol.
3. Apply basic camera and timestamp plausibility rules only where approved.
4. Rank candidates by appearance similarity.
5. Apply a threshold selected on validation data.
6. Return Match, Uncertain, or No Match when supported by the design.
7. Store the decision, candidates, scores, and configuration version.

The V1 association score must clearly separate:

- raw appearance similarity;
- basic camera/time filtering;
- final threshold decision.

Do not add topology, quality, pose, motion, or learned fusion.

### Evaluation

Build labelled same-person/different-person tracklet-pair data. Report:

- precision;
- recall;
- F1;
- false-association rate;
- identity switch rate;
- per-camera-pair results;
- aggregate network results.

Compare at minimum:

1. Embedding retrieval alone.
2. Appearance threshold matching.
3. Appearance plus approved basic camera/time checks.

### Deliverables

- Association service.
- Threshold configuration and selection script.
- Decision/audit record format.
- Association evaluation report.

### Exit gate

The association threshold is frozen from validation data for final testing, and the service produces auditable decisions without using deferred research features.

## 16. Phase 10: Anonymous Global Identity and History

### Objective

Maintain coherent anonymous identities across local tracklets and cameras.

### Work

- Create a global identity when no existing candidate passes the association rule.
- Link observations and tracklets to an identity when a match is accepted.
- Store match confidence and evidence.
- Preserve camera and timestamp history.
- Prevent accidental merging of observations from different people.
- Make assignment behavior deterministic for an identical ordered input.
- Define handling for uncertain matches without forcing them into a confirmed identity.
- Keep local track IDs and global identity IDs distinct in every API and output.

Avoid complex global merging, deferred long-horizon reasoning, and automatic identity restructuring in V1.

### Tests

- Synthetic identity-link fixtures.
- New-identity creation.
- Accepted-link behavior.
- Rejected-link behavior.
- Uncertain-link behavior.
- Different-person non-merge tests.
- History ordering and timestamp tests.
- Repeat-run determinism tests.

### Deliverables

- Identity registry/service.
- Identity-link persistence.
- History query endpoint.
- Synthetic identity evaluation report.

### Exit gate

Known synthetic observations produce the expected anonymous identity grouping and history without invalid cross-person merges.

## 17. Phase 11: End-to-End Offline Pipeline

### Objective

Connect all validated components into one repeatable multi-camera offline run.

### Work

Implement orchestration that:

1. Loads registered camera/video inputs.
2. Creates a processing session.
3. Processes each camera independently.
4. Runs detection and local tracking.
5. Finalizes tracklets.
6. Selects representative observations.
7. Generates OSNet embeddings.
8. Ingests metadata and vectors through FastAPI.
9. Runs cross-camera association in a defined chronological or batch order.
10. Assigns anonymous global identities.
11. Stores identity history.
12. Writes a run manifest and intermediate artifact references.
13. Produces debug overlays and summaries.

Define whether association runs online per finalized tracklet or in a batch after all camera processing. The choice must be documented and used consistently in evaluation.

Support rerunning a session without corrupting or duplicating records. Use processing-session IDs and explicit run configuration.

### Tests

- Small multi-camera fixture run.
- Failure and restart behavior.
- Partial input handling.
- Idempotent or isolated reruns.
- API boundary verification.
- Full synthetic end-to-end test.

### Deliverables

- Offline pipeline command.
- Processing-session manifest.
- End-to-end debug output.
- Reproducible run instructions.

### Exit gate

The pipeline runs from at least three registered recorded cameras to anonymous identity histories without manual database edits or identity relabelling.

## 18. Phase 12: Evaluation, Ablations, and Error Analysis

### Objective

Produce the evidence required to determine whether V1 is complete.

### Work

Implement the benchmark pipeline described in `05_evaluation_and_definition_of_done.md`:

- Load a named split and ground truth.
- Load frozen model/configuration.
- Run the pipeline or load versioned intermediate outputs.
- Compute metrics through shared implementations.
- Save machine-readable predictions and metrics.
- Save a human-readable report.
- Assign a unique evaluation run ID.
- Preserve prior runs rather than overwriting them.

Report:

- detection precision, recall, AP50;
- tracking IDF1, MOTA, ID switches, fragmentation;
- MSMT17 Rank-1, Rank-5, mAP;
- Market-1501 Rank-1, Rank-5, mAP;
- campus Rank-1, Rank-5, mAP;
- association precision, recall, F1, false associations, identity switches;
- global identity purity, completeness, consistency, and end-to-end F1;
- final scripted-query success;
- per-camera results;
- per-camera-pair results;
- difficult-condition results;
- confidence or bootstrap intervals where practical;
- representative successes and failures.

Freeze before final testing:

- model/checkpoint;
- preprocessing;
- detector configuration;
- tracker configuration;
- observation-selection rule;
- association threshold;
- camera set;
- evaluation split;
- software revision.

### Proposed V1 gates

Use the proposed targets in the evaluation plan only after team/faculty approval. The final report must explicitly state any target not met and the approved reason for acceptance.

Important proposed gates include:

- Detection precision and recall at least 0.80 and AP50 at least 0.70.
- Tracking IDF1 at least 0.60 and MOTA at least 0.55.
- Campus Re-ID Rank-1 at least 60%, Rank-5 at least 80%, and mAP at least 40%.
- Association precision at least 0.80, recall at least 0.70, and F1 at least 0.75.
- Global identity purity at least 0.90 and end-to-end identity F1 at least 0.80.
- At least 80% of scripted cross-camera queries passing all end-to-end conditions, with no camera pair below 60% query success.

### Deliverables

- Versioned evaluation command.
- Machine-readable result files.
- Human-readable final report.
- Ablation tables.
- Per-camera/per-pair analysis.
- Failure taxonomy and known limitations.

### Exit gate

The team has evidence for every required module and can distinguish a real V1 failure from an unmeasured or invalid claim.

## 19. Phase 13: Streamlit Demonstration

### Objective

Provide a thin, honest demonstration over the validated FastAPI services.

### Work

Implement only after the pipeline and evaluation are stable:

- Query observation selection or upload from the frozen test package.
- Ranked cross-camera match display.
- Representative crops.
- Camera IDs and timestamps.
- Similarity/match scores.
- Anonymous global identity.
- Identity history timeline.
- Uncertain and failed result display.
- Basic camera/tracklet inspection if useful for debugging.

The UI must call FastAPI and must not implement database writes, matching rules, identity assignment, or duplicated business logic.

### Tests and demo checks

- API client tests with mocked responses.
- Loading/error-state tests where practical.
- Repeatable operator walkthrough.
- At least three scripted participants, including one difficult condition.
- At least three registered cameras.
- No manual data edits or identity relabelling.

### Exit gate

A non-implementing team member can run the documented demo and see the correct metadata, matches, scores, and identity history from the frozen test package.

## 20. Phase 14: Packaging and Reproducible Deployment

### Objective

Package the validated V1 baseline so it can be started in a clean environment and demonstrated consistently.

This is a research-scale local deployment, not a cloud or production deployment.

### Work

Finalize:

- Backend Docker image.
- Streamlit Docker image.
- PostgreSQL/pgvector service and persistent volume.
- Docker Compose environment variables.
- Database migration startup procedure.
- Backend health/readiness behavior.
- UI-to-backend URL configuration.
- Native ML worker setup for the machine with the required model runtime/GPU.
- Model-weight acquisition instructions.
- Dataset acquisition and placement instructions.
- Frozen configuration package.
- Evaluation and demo commands.
- Backup/export instructions for metadata and reports.

The final deployment package must keep raw data and weights external/local, while providing exact instructions for obtaining them. It must not embed secrets, private URLs, or personal identity data.

Recommended deployment modes:

```text
Mode A: Native ML worker + Docker PostgreSQL/backend/UI
Mode B: Docker Compose infrastructure with validated application services
```

A GPU worker container is optional and must not be required for V1 unless the team has separately validated GPU passthrough and reproducibility.

### Deployment verification

- Run from a clean checkout.
- Create a fresh Python 3.11 environment.
- Install documented dependencies.
- Start Docker services.
- Apply Alembic migrations.
- Verify pgvector.
- Start or connect the native worker.
- Process the frozen test package.
- Open the UI.
- Execute the final acceptance walkthrough.
- Confirm no manual database changes are required.
- Confirm all camera, timestamp, identity, and score evidence is traceable.

### Exit gate

Two team members, including one who did not implement the final demo path, can reproduce the V1 run from the documented clean-environment instructions.

## 21. Phase 15: V1 Freeze and Handoff

### Objective

Declare V1 complete only when the evidence and release artifacts satisfy the approved definition of done.

### Work

- Freeze the V1 architecture and configuration.
- Tag the release candidate and final V1 release.
- Store the final evaluation report in the approved documentation/artifact location.
- Document all known limitations and failed cases.
- Document exact model/checkpoint identifiers.
- Document dataset splits and licensing/access notes.
- Record final thresholds and selection procedures.
- Record per-camera and per-camera-pair results.
- Record which proposed targets passed, failed, or were formally excepted.
- Confirm no topology, quality-aware, pose, motion, or dynamic graph claim is presented as V1 capability.
- Create a separate future-work backlog for V2/V3.
- Close or reclassify completed V1 issues.

### Final V1 completion gate

V1 is complete only when:

1. The offline multi-camera pipeline runs end to end.
2. Every module has the validation evidence required by the evaluation plan.
3. Public and campus evaluation protocols are reproducible.
4. Approved targets are met or exceptions are documented and approved.
5. Per-camera and per-camera-pair results are included.
6. The final demo passes without manual identity correction.
7. The repository contains setup, run, configuration, evaluation, and limitation documentation.
8. The final release clearly separates V1 baseline capability from future topology-aware and quality-aware research.

## 22. Recommended GitHub Issue Breakdown

Create these as phase-linked issues after the skeleton is accepted:

### Foundation and contracts

- Define V1 domain data contracts.
- Implement initial SQLAlchemy models and Alembic migrations.
- Add configuration and timestamp policy.
- Add API schema conventions.

### Data and perception

- Define campus recording and annotation protocol.
- Add dataset validation and split manifests.
- Implement recorded-video ingestion.
- Implement YOLO detector adapter.
- Implement ByteTrack adapter.
- Implement tracklet persistence.
- Implement representative observation selection.
- Implement crop generation and inspection.

### Re-ID and storage

- Implement OSNet adapter.
- Add public benchmark evaluation.
- Add campus retrieval evaluation.
- Implement observation/embedding ingestion endpoints.
- Implement pgvector search and filters.

### Association and identity

- Implement validation threshold selection.
- Implement baseline cross-camera association.
- Implement anonymous identity registry.
- Implement identity history queries.
- Add synthetic identity-link tests.

### End-to-end and evaluation

- Implement multi-camera offline orchestration.
- Implement run manifests and reproducibility metadata.
- Implement detection/tracking metrics.
- Implement Re-ID metrics.
- Implement association and identity metrics.
- Implement error analysis reports.

### Demo and release

- Implement Streamlit query flow.
- Prepare frozen demonstration package.
- Validate clean-environment deployment.
- Run two-person acceptance walkthrough.
- Prepare final V1 report and release tag.

Every issue should state:

- scope and non-goals;
- dependencies;
- input/output contracts;
- tests and evaluation evidence;
- documentation changes;
- acceptance criteria;
- likely files/modules affected.

## 23. Parallel Work Rules After Skeleton Completion

Parallel work is appropriate when contracts are stable:

- Dataset protocol and public benchmark documentation can proceed alongside database contracts.
- Detector and tracker adapters can proceed in parallel after detection/track schemas are agreed.
- FastAPI/storage work can proceed alongside local model experiments.
- OSNet benchmark work can proceed alongside video ingestion.
- UI work must wait until API response shapes and validated pipeline outputs exist.
- Final evaluation must wait for frozen pipeline outputs and protected test data.

Changes requiring coordination:

- Shared domain models.
- Alembic migrations.
- API request/response schemas.
- Requirement files.
- Docker Compose.
- Configuration key names.
- Evaluation protocol and metric definitions.

## 24. V1 Release Artifacts

The final V1 release should contain or reference:

- Source code and tests.
- Configuration templates and frozen evaluation configuration.
- Alembic migrations.
- Dockerfiles and Compose configuration.
- Development and deployment guides.
- Dataset and annotation protocol.
- Model acquisition instructions and identifiers.
- Versioned evaluation commands.
- Machine-readable final metrics.
- Human-readable evaluation report.
- Per-camera and per-camera-pair results.
- Error samples and known limitations.
- Final demo instructions and evidence.
- V2/V3 future-work boundary.

It should not contain:

- raw CCTV videos;
- private participant data;
- model weight files;
- secrets;
- generated project-scale embeddings;
- unreviewed experiment claims;
- undocumented manual identity corrections.

## 25. Final Principle

The team should treat each phase as complete only when its output is both implemented and evidenced. A working script without traceable data, tests, configuration, and evaluation is not a completed phase. The V1 release is ready only when the same frozen pipeline can be run by another team member from a clean environment and produce an honest, measurable multi-camera identity history.
