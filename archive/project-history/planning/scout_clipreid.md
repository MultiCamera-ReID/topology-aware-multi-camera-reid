# Topology-aware multi-camera Re-ID · Project completion plan

**Starting point** — main branch foundation  
**Dataset** — SCOUT  
**Model** — CLIP-ReID, initially ViT-B/16  
**Delivery** — Offline multi-camera application, reproducible research results and faculty demonstration

The finished system takes recorded camera videos, detects people, tracks them within each camera, extracts appearance embeddings and reconstructs anonymous journeys across cameras. A reviewer can select a person, inspect the evidence behind each match and compare appearance-only results with topology-aware results.

The research question is whether camera relationships and travel times improve cross-camera association over frozen appearance matching on held-out SCOUT footage.

## Current order

Follow the [incremental camera application plan](incremental_camera_application.md) for the turquoise-and-white redesign, uploads, person search, maps and exports.

Use the [parallel UI redesign and CLIP-ReID training plan](parallel_ui_and_clipreid.md) for current ownership, Git workflow, checkpoint handoff and validation.

Member A keeps the application on frozen CLIP ViT-B/16 and continues the remaining development. Member B can start the [separate CLIP-ReID training experiment](../../../docs/guides/clipreid_finetuning.md) now using only the existing SCOUT training partition. This updates the earlier evaluation-only schedule. Use validation for checkpoint selection and keep test and faculty data reserved. Preserve frozen outputs and never initialize full training from the four-image smoke checkpoint.

Use the [private Linux GPU quick start](../../../docs/guides/clipreid_gpu_walkthrough.md) on an authorized rental or local machine. Member B owns training. Member A keeps the frozen baseline and handles validation integration.

## How to use this plan

Work from main without importing ProjectDemo1. This plan replaces the earlier dataset, OSNet and topology scheduling choices for this project. Preserve compatible requirements in the [SRS](../../../docs/requirements/SRS.md), [SDD](../../../docs/requirements/SDD.md) and [evaluation guide](evaluation_and_definition_of_done.md). Previous dataset-specific targets are historical. Phase 0 defines the acceptance criteria for SCOUT.

Check a task only after verifying its output. At each gate, record the commit, commands, configuration, evidence location, reviewer and any remaining issue in the evidence register below. A phase stays open until its gate passes. Use validation data for development through Phase 8. Reserve the sealed test for Phase 9.

| Phase | Deliverable | Depends on |
|---|---|---|
| 0 | Agreed scope, evaluation rules and working environment | main |
| 1 | Verified SCOUT dataset and frozen partitions | 0 |
| 2 | Frozen CLIP reference | 1 |
| 3 | Appearance-based retrieval baseline | 2 |
| 4 | Camera graph and transition scoring | 1, 3 |
| 5 | Detection and local tracking from videos | 1 |
| 6 | Consistent global identity histories | 3–5 |
| 7 | Persistent backend and integrated pipeline | Contracts from 0, integration through 6 |
| 8 | Faculty application | 7 |
| 9 | Final adaptation and sealed evaluation | 8 |
| 10 | Verified release and submission | 9 |

Start GPU setup and backend contracts during Phase 0. Video processing can proceed with the frozen encoder. Build the evaluation tools alongside each module so the final experiments use tested code.

## Phase 0 — Freeze scope and establish the environment

- [x] Update the README, SRS, SDD, architecture diagram, model configuration and decision records. Supersede ADR 0004 with a CLIP-ReID decision. Keep FastAPI as the database boundary.
- [x] Define contracts for frames, detections, tracklets, crops, embeddings, scored candidates, identities and runs. Specify identifier scope, time units, coordinate format and error handling.
- [ ] Prepare reproducible Python 3.11 application and GPU training environments. Pin dependencies and upstream revisions. Verify CUDA, available GPU memory, disk budget and checkpoint storage. Keep external paths configurable.
- [ ] Confirm dataset and model permissions for training, faculty display and redistribution. Keep raw media, credentials, weights and generated artifacts outside Git. Document access, retention and deletion.
- [x] Run CPU unit tests without Docker, data or weights. Start PostgreSQL with pgvector, apply Alembic migrations and exercise FastAPI health and Streamlit startup. Document commands and expected results.
- [x] Draft the evaluation protocol. Define primary association F1, minimum acceptable performance, maximum recall loss, query success criteria, resource budget and comparison rules. Finalize numerical targets after the Phase 1 coverage audit and before training. Record who approved them.

**Gate 0** — A second developer can install the foundation, run the smoke checks and identify the inputs and outputs of every module. A GPU training location and media storage plan are recorded.

## Phase 1 — Prepare SCOUT and prevent data leakage

- [x] Inventory MOT files using [inspect_scout.py](../../../scripts/data/inspect_scout.py). The inspected archive contains 25 camera files in sequence 1 and 23 in sequence 2. File counts alone do not establish annotation quality.
- [ ] Locate the media, verify archive integrity and map every usable video to a sequence, camera and annotation file. Record missing files, checksums, duration, frame rate, resolution and timestamp offsets.
- [ ] Verify the release against [SCOUT documentation](https://scout.epfl.ch/). For the first release, begin with the first eight fully annotated cameras of sequence 1. Record trusted and pseudo-labelled sources separately. Confirm exact camera IDs.
- [ ] Implement a reader and overlay viewer. Check frame origin, box coordinates, ignored rows, cross-camera ID consistency, ID reuse between sequences, clock alignment and simultaneous views. Review sampled frames and transitions manually.
- [ ] Produce counts of usable people, camera pairs, cross-camera positives, trajectories, transitions, crop sizes and annotation gaps. Verify that the selected cameras provide enough evidence to evaluate topology. Narrow unsupported claims if coverage is sparse.
- [ ] Generate bounded person crops with deterministic sampling and quality checks. Preserve source frame, camera, time, box, original identity, label quality and exclusion reason. Estimate storage on a small subset before scaling.
- [ ] Use the training partition for the isolated experiment and retain identity-disjoint validation, sealed test and faculty partitions. Keep all views of each person together. Define query/gallery rules, cross-camera positives, distractors and treatment of queries without positives.
- [ ] Reserve continuous multi-camera clips for video evaluation and demonstration. Reconcile mixed-identity scenes with the split by excluding overlapping training identities and documenting ignored regions. Test for shared identities, duplicate crops and reused evaluation footage.
- [ ] Freeze versioned manifests, hashes, seed, split statistics, evaluation thresholds and metric definitions. Keep labels accessible to scoring code only during evaluation. Exclude pseudo-labels from primary ground truth.

**Gate 1** — The dataset can be regenerated from documented commands. Overlays align across verified cameras, split checks pass and each scored partition has sufficient cross-camera coverage. Stop and revise the protocol if trusted labels cannot support the planned evaluation.

## Phase 2 — Establish frozen CLIP inference

- [x] Pin the [reference implementation](https://github.com/Syliz517/CLIP-ReID) and pretrained weights. Implement the SCOUT adapter with training identity remapping, camera metadata, identity-balanced sampling and separate inference transforms.
- [x] Establish frozen CLIP retrieval results on validation. Save preprocessing, embedding shape, normalization and baseline rankings.
**Gate 2** ? Frozen evaluation repeats with the pinned model and identical rankings protocol.

## Phase 3 — Establish appearance-only retrieval

- [x] Start with annotated crops and tracklets to isolate retrieval quality. Implement batched inference, normalized embeddings and a normalized mean tracklet descriptor.
- [x] Implement cosine retrieval with cross-camera filtering, Top-K results, deterministic tie handling and an unmatched option. Keep incompatible model versions separate.
- [x] Test ranking, camera exclusions, empty galleries, invalid vectors and known matches using small fixtures. Verify mAP and cumulative matching accuracy against hand-calculated examples.
- [x] Expose optional acceptance and margin controls. Report ranks without fitting thresholds on SCOUT. Save per-camera-pair scores, ranked examples, latency and false matches.

**Gate 3** — A selected observation retrieves reproducible ranked candidates from other cameras. Freeze the appearance baseline and its validation report for later comparison.

## Phase 4 — Model camera topology and time

- [x] Build a directed NetworkX graph from camera calibration and independently specified scene geometry. Distinguish simultaneous visibility from travel between camera views. Record support counts, direction, transition frequency and travel-time distributions.
- [x] Handle clock uncertainty, sparse edges, unseen routes and missing timestamps. Fall back to appearance when topology evidence is insufficient. Verify that plausible overlap is preserved.
- [x] Implement generic time filtering, adjacency scoring and camera-pair travel-time scoring as separate switches. Normalize score components and predeclare weights independently of SCOUT labels.
- [x] Store graph version, geometry manifest hash, candidate scores, rejection reasons and fallback decisions. Test known transitions, impossible times, reversed routes and unknown edges.
- [x] Visualize the camera graph and review errors by camera pair. Measure correct candidates lost during filtering.

**Gate 4** — Identical input candidates can be scored with each experimental variant. Every decision is traceable and no evaluation trajectory contributed to graph estimation.

## Phase 5 — Process real camera videos

- [x] Register an arbitrary set of cameras and videos. Preserve source timestamps, offsets and frame identifiers. Handle missing frames and corrupt input explicitly.
- [x] Integrate YOLOv8 person detection and independent ByteTrack instances. Advance trackers on empty frames. Test occlusion, entry, exit, ID reuse and variable frame rates.
- [x] Build tracklets and select representative crops using confidence, visibility, size and temporal diversity. Bound memory with streaming or a second decoding pass.
- [x] Feed selected crops through the Phase 2 encoder. Keep ground-truth boxes and identities outside the inference path.
- [x] Evaluate detection precision, recall and AP50 plus local tracking IDF1, HOTA, MOTA, fragmentation and ID switches on trusted validation clips. Profile throughput and peak memory.

**Gate 5** — A single command processes raw videos into camera-local tracklets and embeddings without annotations or manual corrections. The report distinguishes detection errors from tracking errors.

## Phase 6 — Resolve global identities

- [x] Generate eligible tracklet pairs, score each once and resolve competing matches before writing memberships. Define when one-to-one constraints apply and allow unmatched people.
- [x] Prevent incompatible simultaneous same-camera assignments and transitive conflicts. Allow valid overlapping camera views. Assign each tracklet to exactly one anonymous identity within its run.
- [x] Generate chronological histories with crops, camera, timestamps, component scores, confidence and decision reasons. Preserve rejected alternatives.
- [x] Test shuffled input, similar clothing, missed detections, conflicting three-camera chains, repeated association and isolated tracks. Compare memberships independently of generated ID names.
- [x] Score annotated and predicted tracklets separately. Report pairwise precision, recall, F1, false merges, splits, purity and completeness.

**Gate 6** — Repeated runs produce consistent memberships. A reviewer can reconstruct why a journey was accepted and identify false merges and missed links.

## Phase 6.1 - Identity accuracy and failure analysis

- [x] Compare calibrated matching against frozen controls and audit fragmentation, descriptor exclusions and error cases. See [results](identity_accuracy_analysis.md). The Phase 6 default remains unchanged.

## Phase 7 — Integrate storage, APIs and pipeline execution

- [x] Create reviewed Alembic migrations for sources, runs, run-video membership, tracklets, observations, model versions, vectors, graph versions, decisions, identities, links and evaluation summaries.
- [x] Add run-scoped constraints and indexes. Validate vector dimensions and compare pgvector rankings with exact cosine retrieval on fixtures.
- [x] Expose registration, processing status, search, identity history, topology and evaluation through FastAPI. Route application workers and Streamlit through the API. Document requests and errors.
- [x] Support pending, running, failed and completed runs. Implement safe retries, checkpoint recovery, transactional writes and per-run artifact directories.
- [x] Test empty installation, migration, backup and restore, repeated ingestion, interrupted processing, invalid requests and isolation across two runs. Add CPU unit and disposable database integration tests to CI.

[Phase 7 results](storage_and_api_results.md) and [execution guide](../../../docs/guides/local_execution_and_api.md).

**Gate 7** — One documented workflow registers videos, processes them, persists results and retrieves a complete history through the API. Restarting services preserves results and retries create no duplicates.

## Phase 8 — Deliver the faculty application

- [ ] Build Streamlit views for dataset coverage, processing status, model version and performance. Support synchronized camera replay with boxes and consistent anonymous ID colours.
- [ ] Allow a person selection to open a ranked gallery and ordered journey with timestamps, camera graph, scores and rejected candidates.
- [ ] Compare appearance-only and topology-aware matching side by side on the same query. Label recorded results, live processing and annotated reference views clearly.
- [ ] Prepare a reserved faculty session with successful, ambiguous and failed examples. Include an offline replay fallback, expected outputs and recovery instructions.
- [ ] Rehearse startup, processing, search and replay on the presentation machine. Test empty results, unavailable media and backend errors.

**Gate 8** — A reviewer can follow the demonstration guide without editing code, correcting identities or accessing sealed test examples.

## Phase 9 — Final model adaptation and research evaluation

- [ ] Demonstrate the frozen application and lock the baseline. Verify the SCOUT training split and runtime compatibility. Member B can carry out training in parallel before integration.
- [ ] Run a small GPU batch, verify losses and gradients, overfit a tiny training subset and test checkpoint resume. Choose batch size and precision from measured memory use.
- [ ] Run Stage 1 prompt learning with training identities only. Version cached image features and learned prompts against the model and manifest.
- [ ] Run Stage 2 image encoder fine-tuning. Record losses, optimizer, schedule, seeds, hardware, runtime and validation Rank-1, Rank-5, Rank-10 and mAP. Select the checkpoint using validation mAP.
- [ ] Export the inference checkpoint, checksum, preprocessing contract and model card. Test reload in a fresh process and verify equivalent embeddings within a documented tolerance.

- [ ] Repeat validation with the adapted model in a separate cache before the sealed comparison.

Freeze the code revision, data manifests, weights, graph, thresholds, scoring scripts and environment before opening the sealed test. Run all prespecified comparisons together.

| Experiment | Inputs | Question |
|---|---|---|
| E1 | Frozen CLIP on annotated crops | How strong is the starting encoder? |
| E2 | Fine-tuned CLIP-ReID, appearance only | What changed after fine-tuning? |
| E3 | E1 and E2 separately plus generic time | What does timing alone contribute? |
| E4 | E1 and E2 separately plus adjacency | What does camera connectivity contribute? |
| E5 | E1 and E2 separately plus topology and pair-specific timing | What does the combined method contribute? |
| E6 | Predicted detections and tracks, appearance-only and combined variants | Does the benefit survive video processing errors? |

- [ ] Use identical eligible queries and galleries within each comparison. Report annotated and predicted inputs separately. Evaluate E6 variants on identical predicted tracks.
- [ ] Publish retrieval, detection, tracking, association, identity and resource metrics from Phases 2–6. Include denominators, per-camera and per-pair results, uncertainty, candidate reduction, recall loss and runtime.
- [ ] Score scripted journeys after optimal label mapping. Require a query ID, all expected cross-camera links, no foreign participant and correct camera order and timing for each successful query.
- [ ] Compare results with the frozen acceptance criteria. Record failures, representative examples, limitations and negative findings. Claim improvement only where supported.
- [ ] Archive raw predictions and reports. If test results drive further tuning, disclose this and obtain an independent holdout before making new confirmatory claims.

**Gate 9** — All comparisons are reproducible and the research question is answered. A negative result is a valid finding. Missed engineering targets remain open until corrected and independently verified or explicitly documented as approved scope changes.

## Phase 10 — Package, verify and submit

- [ ] Publish setup, data preparation, training, evaluation, API, deployment and demo instructions. Include exact commands, dependency locks, environment examples, migrations, Docker Compose and hardware requirements.
- [ ] Bundle release configuration, model card, dataset protocol, experiment manifests, artifact hashes and authorized retrieval instructions. Scan tracked files for secrets, raw media and restricted assets.
- [ ] Finalize architecture diagrams, database ER diagram, algorithm pseudocode, research report, comparison figures, limitations, faculty slides and permitted backup recording.
- [ ] Have a second person reproduce the workflow from a clean checkout using documented external inputs. Verify CPU tests, database tests, GPU inference, training smoke test, full video processing, metric regeneration and UI rehearsal.
- [ ] Resolve blocking defects, record accepted limitations and obtain team sign-off. Tag the verified commit, archive release evidence and record submission confirmation.

**Gate 10** — A reviewer can install the release, reproduce the reported evaluation from archived predictions, rerun the pipeline and demonstrate the system using only the handoff materials and authorized inputs.

## Evidence register

Replace each dash with the evidence location, commit and review date. Keep restricted outputs in authorized storage.

| Phase | Required evidence | Record |
|---|---|---|
| 0 | Decisions, environment checks, protocol draft | — |
| 1 | Coverage report, overlays, split audit, approved targets | [Pilot evidence, gate open](scout_pilot.md) |
| 2 | Training logs, model card, checkpoint reload test | [Pilot evidence, gate open](scout_pilot.md) |
| 3 | Baseline rankings and validation metrics | [Frozen validation report](appearance_baseline.md) |
| 4 | Graph provenance and scoring tests | [Geometry and validation results](camera_geometry_and_timing.md) |
| 5 | Video run manifest and detector/tracker report | [Automatic validation results](automatic_tracking_results.md) |
| 6 | Assignment tests and identity error analysis | — |
| 7 | CI results, API workflow and recovery test | — |
| 8 | Faculty script and rehearsal results | — |
| 9 | Frozen experiment bundle and final findings | — |
| 10 | Clean reproduction, release tag and submission receipt | — |

## Final definition of done

- [ ] All eleven gates have evidence and every required deliverable is accessible.
- [ ] The fine-tuned model, data partitions and evaluation are reproducible without leakage.
- [ ] Raw SCOUT videos produce searchable anonymous journeys without manual correction.
- [ ] The faculty demonstration works on the target hardware and shows both methods and their failure cases.
- [ ] The final report answers the research question and accurately states which targets were met.
- [ ] No blocking defects remain. The reviewed release, documentation and submission materials are delivered.
