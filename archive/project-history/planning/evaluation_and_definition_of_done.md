# 05 - Evaluation Plan and Definition of Done

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Scope:** V1 multi-camera person Re-ID baseline  
**Status:** Draft for team and faculty approval

---

## 1. Purpose

This document defines how the team will decide whether V1 works and whether it is complete. It converts the V1 scope into measurable evaluation gates for:

- person detection quality,
- within-camera tracking continuity,
- Re-ID retrieval performance,
- cross-camera association,
- end-to-end anonymous identity assignment.

V1 is complete only when the pipeline is reproducible, its results are measured against labelled data, its known failure cases are documented, and the final demo passes the acceptance check in Section 10.

The targets below are **proposed V1 targets**. The team must approve them before final experiments begin. A pilot run may be used to verify that the annotation protocol and metric implementation are working, but targets must not be changed after inspecting final test results without recording the reason in the evaluation report.

---

## 2. V1 Evaluation Boundary

The evaluation covers the V1 pipeline:

```text
Video -> Detection -> Camera-local Tracking -> Tracklets
      -> Representative Observations -> Re-ID Embeddings
      -> Cross-camera Matching -> Anonymous Global Identities
```

The following are not V1 acceptance requirements:

- learned camera topology,
- topology-constrained candidate generation,
- quality-aware identity fusion,
- pose/body-structure fusion,
- dynamic graph updates,
- real-time throughput,
- face recognition or named-person identification.

Basic camera and time filtering is allowed because it is already part of the V1 association design. It must be reported separately from appearance similarity so that the baseline remains interpretable.

---

## 3. Evaluation Datasets and Splits

### 3.1 Public Re-ID benchmarks

| Dataset | Role | Required split | Leakage rule |
|---|---|---|---|
| MSMT17 | Primary public Re-ID benchmark | Official train/query/gallery split | No test identities or images may be used for training or threshold tuning |
| Market-1501 | Supporting public Re-ID benchmark | Official train/query/gallery split | No test identities or images may be used for training or threshold tuning |

Public benchmarks measure the quality of the embedding and retrieval layer under established protocols. They do not replace campus end-to-end evaluation.

### 3.2 Campus dataset

The campus-like dataset is the final domain validation set. The planned prototype contains approximately 3-4 fixed cameras and approximately 5 participants, with repeated routes and controlled difficult conditions where feasible.

The dataset must have separate sessions for:

- development/training,
- validation and threshold selection,
- held-out final testing.

The final test session must not be used for model training, threshold selection, or manual identity-link correction. Every scripted participant route must have ground truth for participant ID, camera ID, entry time, exit time, and expected cross-camera transitions. The recording protocol must include a mixture of normal, lighting-change, direction-change, occlusion, stopping, and low-quality cases where feasible.

### 3.3 Evaluation units

Metrics must be computed at the level appropriate to the module:

- frame/detection level for detection,
- frame/track level for tracking,
- query/gallery level for Re-ID,
- tracklet-pair level for cross-camera association,
- identity/session level for end-to-end assignment.

Every evaluation run must record dataset split, model/checkpoint, configuration, threshold values, camera set, and software revision.

---

## 4. Metrics and Proposed Targets

Targets are minimum gates for the final V1 test run, not claims about current performance. Results must include the metric value, confidence interval or bootstrap interval where practical, and an error analysis.

### 4.1 Detection quality

Use person-only ground-truth bounding boxes on a labelled campus validation/test subset.

| Metric | Proposed campus V1 target | Why it matters |
|---|---:|---|
| Precision at the selected operating point | >= 0.80 | Limits false person tracks |
| Recall at the selected operating point | >= 0.80 | Prevents missed people from disappearing before Re-ID |
| AP50 | >= 0.70 | Summarizes person localization quality |

The selected confidence threshold must be frozen using the validation split. Detection results must also include per-camera precision and recall; an aggregate score must not hide a camera that fails substantially.

### 4.2 Tracking continuity

Evaluate ByteTrack or the selected V1 tracker on annotated campus clips. Use standard MOT-style matching with a documented IoU threshold.

| Metric | Proposed campus V1 target |
|---|---:|
| IDF1 | >= 0.60 |
| MOTA | >= 0.55 |
| ID switches | <= 10 per 10 minutes of labelled footage |
| Fragmentation rate | <= 0.25 fragments per ground-truth trajectory |

IDF1 is the primary tracking gate because it measures identity continuity. MOTA is a supporting aggregate metric. Fragmentation must be reported per camera and separately for occlusion-heavy clips. A short disappearance that causes a new local tracklet must be counted consistently with the annotation protocol, not silently treated as an association success.

### 4.3 Re-ID retrieval performance

For each query, exclude the query image itself from the gallery and apply the standard dataset protocol. For campus data, use cross-camera queries and exclude same-tracklet matches from the primary cross-camera result.

| Dataset | Rank-1 | Rank-5 | mAP |
|---|---:|---:|---:|
| MSMT17 | >= 50% | >= 70% | >= 25% |
| Market-1501 | >= 80% | >= 90% | >= 65% |
| Campus held-out test | >= 60% | >= 80% | >= 40% |

Rank-1 is the primary retrieval gate. Rank-5 indicates whether the correct identity remains in the practical review set, and mAP measures ranking quality across all relevant gallery items. The exact campus target may be revised only before final testing if the team approves a documented pilot-based calibration.

### 4.4 Cross-camera association

Build a labelled set of candidate tracklet pairs from different cameras. Each pair must be labelled as same-person or different-person. Report results at the selected association threshold and include a separate unknown/uncertain outcome if the implementation supports it.

| Metric | Proposed campus V1 target |
|---|---:|
| Association precision | >= 0.80 |
| Association recall | >= 0.70 |
| F1 score | >= 0.75 |
| False association rate | <= 0.20 |
| Identity switch rate after association | <= 0.15 per evaluated identity sequence |

Report the results for each camera pair and for the aggregate camera network. A system must not pass based only on easy camera pairs. At least one repeated route across every camera pair used in the final demo must be represented in the evaluation set.

### 4.5 Identity consistency and matching quality

These metrics evaluate whether local observations are grouped into coherent anonymous identities after the association layer.

| Metric | Proposed campus V1 target | Definition |
|---|---:|---|
| Global identity purity | >= 0.90 | Fraction of assigned observations whose dominant ground-truth person is the assigned identity |
| Identity completeness/recall | >= 0.75 | Fraction of ground-truth cross-camera observations recovered in the correct identity |
| Identity consistency | >= 0.85 | Fraction of evaluated identity sequences with no incorrect cross-camera link |
| End-to-end identity F1 | >= 0.80 | F1 over observation-to-global-person assignments |

Purity protects against merging different people. Completeness protects against producing many overly fragmented identities. Both must be reported because a system can achieve high purity by creating a new global ID for nearly every observation.

### 4.6 End-to-end identity assignment

For each labelled participant sequence, compare the system's anonymous global IDs with ground truth after optimal label mapping. A sequence counts as correctly assigned only when:

1. the query observation receives a global ID;
2. the expected observations in the other cameras are linked to that same global ID;
3. no observation from a different participant is linked to it;
4. the reported camera order and timestamps are consistent with the recorded evidence.

The proposed final gate is **at least 80% of scripted cross-camera identity queries passing all four conditions**, with no camera pair below 60% query success. The demo must display the remaining failures rather than hiding or manually correcting them.

---

## 5. Baselines and Ablation Requirements

The evaluation must distinguish component quality from the complete system.

At minimum, report:

1. Re-ID embedding retrieval without cross-camera association logic.
2. Baseline appearance matching using the selected threshold.
3. Baseline appearance matching plus the approved basic camera/time plausibility checks.
4. The final V1 end-to-end pipeline.

If OSNet is replaced or a second model such as CLIP is evaluated, use the same splits, gallery rules, and threshold-selection procedure. Improvements must be attributed to the model or the association logic, not to a changed evaluation protocol.

Topology-aware, quality-aware, or pose-aware methods may be recorded as future experiments, but they must not be required to pass the V1 baseline gate.

---

## 6. Module Validation Strategy

| Module | Validation evidence required | Pass condition |
|---|---|---|
| Video ingestion and camera registry | Fixture videos with known camera IDs, timestamps, and frame counts | Every output preserves the correct source camera and time metadata |
| Detection | Labelled frames and per-camera precision/recall/AP report | Detection targets in Section 4.1 pass on the held-out campus subset |
| Tracking | MOT-style annotations, rendered track overlays, IDF1/MOTA/fragmentation report | Tracking targets in Section 4.2 pass; local IDs remain camera-scoped |
| Tracklets and observations | Unit tests plus saved crop inspection | Tracklet boundaries, timestamps, boxes, and representative crops are reproducible and traceable |
| Re-ID embedding extraction | Deterministic fixture inference and public benchmark evaluation | Embeddings have the expected dimension/normalization and public/campus retrieval targets pass |
| Storage and vector search | Integration test against PostgreSQL + pgvector with known vectors | Insert, retrieve, camera/time filter, and observation linkage return expected records |
| Cross-camera association | Labelled same/different tracklet-pair set and threshold report | Association precision, recall, F1, and false-association targets pass |
| Global identity assignment | Synthetic identity-link fixtures and campus sequence evaluation | No invalid merges in fixtures; identity and end-to-end targets pass |
| API | Endpoint tests for ingestion, search, matches, and identity history | Expected status codes and payload schemas are stable and errors are explicit |
| Streamlit demo | Repeatable operator walkthrough using the frozen test package | Final demo acceptance check in Section 10 passes without manual data edits |

---

## 7. Benchmark Pipeline Design

The evaluation pipeline must be executable from a documented command or script and must produce machine-readable results plus a human-readable report.

### Required pipeline stages

1. Load a named dataset split and its ground truth.
2. Load a frozen model and configuration.
3. Run detection and tracking, or load versioned intermediate outputs.
4. Generate representative observations and embeddings.
5. Run public Re-ID retrieval or campus association evaluation.
6. Compute metrics using one shared implementation per metric.
7. Save predictions, configuration, metrics, and error samples under a unique evaluation run ID.
8. Generate a report containing aggregate results, per-camera results, per-camera-pair results, and known failures.

The pipeline must support re-running evaluation without overwriting prior results. It must make it possible to compare two model or threshold configurations on exactly the same split.

### Reproducibility requirements

- Record random seeds where applicable.
- Record model weights/checkpoint identifiers and preprocessing settings.
- Freeze thresholds using validation data only.
- Keep the final test labels and results separate from training artifacts.
- Store the evaluation configuration with the result, not only in a notebook.

---

## 8. Final Demo Acceptance Check

The final V1 demo uses a frozen, labelled campus test package and a clean environment. It must be run by at least two team members, including one person who did not implement the final demo path.

The operator must:

1. Load recorded footage from at least three registered cameras.
2. Process the footage through the shared offline pipeline.
3. Select a query observation from Camera 1.
4. Retrieve and display matches from at least two other cameras.
5. Show the anonymous global identity, camera IDs, timestamps, representative crops, and similarity/match scores.
6. Repeat the query for at least three scripted participants, including one difficult condition.
7. Show at least one known uncertain or failed case with an honest outcome, if present.
8. Confirm that the displayed identity history matches the ground-truth route after the run.

The demo passes when:

- the pipeline completes without manual database edits or identity relabelling;
- all required cameras and timestamps remain traceable;
- at least 80% of scripted queries satisfy the end-to-end rule in Section 4.6;
- no demonstrated query creates a known cross-person identity merge;
- the operator can reproduce the result from the documented commands and frozen configuration.

The demo is evidence of usability, not a substitute for the full metric report.

---

## 9. V1 Completion Checklist

### Evaluation plan and approval

- [ ] This document is reviewed and approved by the full team and faculty guide.
- [ ] Dataset roles, splits, annotation protocol, metrics, and proposed targets are agreed.
- [ ] Any approved target changes are recorded with a reason before final testing.

### Data and ground truth

- [ ] MSMT17 and Market-1501 evaluation access and official protocols are documented.
- [ ] Campus recordings have participant, camera, timestamp, route, and transition ground truth.
- [ ] Campus train, validation, and held-out test sessions are separated.
- [ ] No final-test data or labels were used for training or threshold tuning.

### Pipeline and validation

- [ ] Video ingestion preserves camera and timestamp metadata.
- [ ] Detection and tracking reports meet Section 4 targets.
- [ ] Tracklets and representative observations are reproducible and inspectable.
- [ ] Re-ID reports include Rank-1, Rank-5, and mAP for all required datasets.
- [ ] Cross-camera association reports include precision, recall, F1, false associations, and identity switches.
- [ ] Global identity reports include purity, completeness, identity consistency, and end-to-end F1.
- [ ] Storage, vector search, API, and identity-history integration tests pass.
- [ ] Per-camera and per-camera-pair failures are reviewed and documented.

### Release and demonstration

- [ ] A versioned benchmark pipeline produces the final metrics report.
- [ ] The final demo acceptance check passes from a clean environment.
- [ ] The V1 architecture and non-goals are frozen.
- [ ] Known limitations and future V2/V3 work are documented.
- [ ] The final V1 report includes commands, configuration, model identifiers, results, error analysis, and evidence from the demo.

The V1 release is **not complete** until all required checklist items are checked and the team explicitly agrees that the evidence is sufficient.

---

## 10. Definition of Done

V1 is done when all of the following are true:

1. The complete offline pipeline runs from multi-camera recorded video to anonymous global identity history.
2. Each module has the validation evidence listed in Section 6.
3. The public benchmark and campus evaluation protocols are frozen and reproducible.
4. The proposed detection, tracking, Re-ID, cross-camera, and end-to-end targets are met, or any exception is explicitly approved and documented.
5. Results include per-camera and per-camera-pair analysis, not only one aggregate score.
6. The final demo passes without manual identity correction or hidden data preparation.
7. The repository contains the final evaluation report, configuration, run instructions, and known limitations.
8. All team members agree that V1 is complete and that topology-aware and quality-aware research features remain clearly labelled as future scope unless separately approved.

This definition prevents a visually convincing demo from being treated as a validated system, and prevents a strong isolated Re-ID score from being treated as end-to-end identity success.

---

## 11. Required Final Evaluation Report

The final report must contain:

- dataset descriptions and licensing/access notes;
- annotation and split definitions;
- model and configuration identifiers;
- threshold-selection procedure;
- detection, tracking, Re-ID, association, identity, and end-to-end metrics;
- public benchmark comparison where protocol permits;
- per-camera and per-camera-pair results;
- ablation/baseline comparison;
- representative successes and failures;
- error analysis and known limitations;
- final demo evidence;
- a statement confirming whether the V1 definition of done was satisfied.

The report is the final source of truth for the V1 claim. A metric that was not produced under the approved protocol must not be presented as a V1 acceptance result.