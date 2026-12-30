# Project audit and completion plan

Reviewed 21 December 2026. Scope covers local main fbb4652 and ProjectDemo1 4a3f75a, the orientation guide, project requirements, planning documents, local media and saved outputs. Implementation paths below refer to ProjectDemo1. Use git show ProjectDemo1:app/matching/associator.py from main to inspect a file without switching branches.

## Release decision

The repository supports a prototype claim. It cannot yet establish cross-camera accuracy or a topology benefit. Use docs/requirements/SRS.md for behavior, docs/decisions/ADRs for design choices and archive/project-history/planning/evaluation_and_definition_of_done.md for acceptance. Treat the faculty demo as an earlier milestone. The orientation guide describes a different checkout. Update it and the README together after selecting the integration branch.

## Evidence

- main has the health API, configuration, database foundation, UI shell and scaffold scripts. ProjectDemo1 contains all main commits plus 25. Preserve that work. Review the replacement of 0001_foundation_baseline with 16a8d7eaf58d before migrating any existing database. Test both empty installation and upgrade from a copy of a foundation database.
- The demo adds video registration, frame ingestion, YOLO detection, ByteTrack, representative crops, OSNet, pgvector search, matching, identity links and Streamlit inspection. This is source-level evidence. Neither a fresh inference run nor a live database or UI test was performed.
- Both revisions returned one health test pass and one opt-in database test skip under the local .venv. Demo tests were run from a temporary source archive. This does not verify a clean dependency install. No automated end-to-end coverage was demonstrated.
- OpenCV reports 350 and 262 frames at approximately 33.30 and 33.38 fps, both 1594 x 720. The clips last about 10.5 and 7.8 seconds. Registration gives them a common start. Verify actual synchronization. The default 300-second gap cannot exclude any pair within this demo.
- docs/research/findings/demo_v1_results.md reports 34 tracklets, 88 observations, 88 embeddings, 272 matches and 21 identities. Local artifacts/evaluation/demo_v1_results.json reports 102, 264, 264, 3845 and 114 respectively. There are 264 local JPEGs. The first three totals tripled. Repeated processing is plausible, but these files do not prove the cause. The evaluator counts entire tables and reports stored positive rows. Neither set measures true matches. The participant, route and transition CSVs contain only headers.
- OSNetExtractor builds osnet_x1_0 with pretrained=True and 1000 classes. This does not document a particular person Re-ID checkpoint. Verify the weights before interpreting similarity. No accuracy estimate is justified.

## Ordered backlog and acceptance tests

### 1. Establish a reproducible demo

- [ ] Integrate from ProjectDemo1 in a review branch. Reconcile setup instructions, actual entry points, migration history, Python and dependency pins. Add CI for unit tests and a disposable PostgreSQL/pgvector instance.
- [ ] Run from an empty environment through registration, processing, search and viewer. Record Git revision, input hashes, camera offsets, model weight hashes and provenance, preprocessing, thresholds, hardware, seeds, duration and failures. Preserve historical outputs separately.
- [ ] Replace run_v1_pipeline.py's all-video query and first-video session reference with explicit recording selection and run-to-video membership. Scope matching, retrieval, identity history, files and evaluation to run and compatible model. Track pending, failed and complete states. Make retries safe with unique keys and transactions.
- [ ] Prove that two runs retain independent results, repeating association adds no duplicates, interruption can be recovered, and an unrelated recording cannot change the first report. Compare equivalent memberships independent of generated UUIDs.

### 2. Correct identity decisions

- [ ] In app/matching/associator.py the average only includes distances already below threshold. One good crop can therefore accept a pair despite contrary evidence. Each direction can create match rows. A later assignment can overwrite the in-memory ID after earlier links have been written.
- [ ] Define a symmetric tracklet score, initially cosine between normalized mean descriptors. Score each eligible unordered pair once. Tune acceptance and ambiguity margins on validation only. Keep unmatched singletons. Record candidate scores, rejection reasons, time gap and model version.
- [ ] Resolve conflicts before persisting final memberships. Prevent impossible simultaneous same-camera assignments and test transitive conflicts. Enforce one current assignment per observation per run. Verify order independence with shuffled input, lookalikes, distractors, missing embeddings and conflicting three-camera chains.
- [ ] Advance ByteTrack on empty frames. Test long gaps, frame dimensions, dropped frames, real timestamps, camera-local ID reuse and crop bounds. Replace full-video frames_buffer with bounded sampling or a second decoding pass. Measure peak RAM on longer inputs.
- [ ] Verify a documented Re-ID checkpoint loads, fail on incompatible weights, and test RGB preprocessing, finite unit vectors, dimension and pgvector ranking against known distances. Batch extraction and replace nested database calls with filtered candidate retrieval after establishing correctness.

### 3. Complete the documented interfaces

- [ ] Follow ADR 0003 and the SRS. The demo pipeline, matcher and Streamlit access SQLAlchemy directly. Move persistence behind FastAPI services and expose run status, ingestion, candidate retrieval, decisions and chronological identity history. Test invalid vectors, camera exclusion, empty results, retries and missing files.
- [ ] Demonstrate a query leading to ordered crops, camera and time, similarity evidence and uncertain or rejected decisions. Verify one, two and three or more cameras without hard-coded pairs. Include a failure in the demo.

### 4. Validate V1

Begin annotation alongside step 1. Freeze access permissions, retention, pseudonymous IDs, camera clocks, frame boxes, trajectories, routes, transition times, distractors and query/gallery rules. Review labels independently. Separate campus training, validation and held-out sessions. Document public benchmark access and use official protocols. Keep final labels out of threshold selection.

Replace scripts/evaluation/evaluate_association.py counts with run-scoped scoring against ground truth. Test the scorer on hand-calculated perfect, split, merged, missed and false-positive examples. Publish denominators, uncertainty, per-camera and per-pair failures. Use optimal label mapping where required.

| Proposed gate from plan 05 | Target |
|---|---|
| Detection | Precision and recall each >= .80, AP50 >= .70 |
| Tracking | IDF1 >= .60, MOTA >= .55, fragmentation <= .25 per trajectory |
| MSMT17 Rank-1 / Rank-5 / mAP | 50 / 70 / 25 percent minimum |
| Market-1501 in same order | 80 / 90 / 65 percent minimum |
| Held-out campus in same order | 60 / 80 / 40 percent minimum |
| Association | Precision >= .80, recall >= .70, F1 >= .75, false association rate <= .20, switches <= .15 per sequence |
| Global identities | Purity >= .90, completeness >= .75, consistency >= .85, end-to-end F1 >= .80 |
| Scripted queries | >= 80 percent overall and >= 60 percent for every camera pair |

A passing query has an ID, retrieves expected cross-camera observations under that ID, contains no other participant and preserves camera order and timing. Publish commands, configs, baselines, failures, limitations, demo evidence and approved exceptions. Require clean reproduction without manual correction and team sign-off.

### 5. Answer the topology research question

Freeze V1 first. Collect routes with multiple plausible destinations, impossible transitions, overlapping views and unseen routes. Define a directed camera graph and travel-time distributions from training evidence, with a fallback for unknown edges and clock uncertainty. Compare appearance alone, appearance plus generic time, adjacency constraints and pair-specific travel times on identical held-out queries and frozen embeddings. Measure false merges, lost recall, identity F1, switches, query success and runtime by pair. Report negative outcomes and sensitivity to timing errors. Evaluate quality weighting separately to isolate its effect. A reproducible comparison completes the experiment even if topology fails to improve results.
