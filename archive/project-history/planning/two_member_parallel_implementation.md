# Two-person implementation plan · Phases 5–10

Prepared 22 December 2026. Use this checklist with [master plan 08](scout_clipreid.md) and the [Git workflow](../../../docs/guides/GIT_GITHUB_WORKFLOW.md). Assign the two GitHub handles to A and B before opening issues. Task IDs below are planning IDs. Use actual GitHub issue numbers in pull requests.

## First day

1. **Member A** publishes the existing Phase 2–4 implementation through a reviewed baseline PR. At planning time main and origin/main pointed to b9ea843, while the encoder, topology, evaluation and supporting files were still local changes. Recheck before acting. A teammate pulling b9ea843 alone will miss this work.
2. **Member B** prepares the synthetic test cases, checks Python 3.11 and Docker and creates the Phase 5 issues while A prepares the PR. Review the PR from a clean checkout.
3. **Both** pull the merged baseline, record the SHA and agree on the record shapes below. A owns the contract definitions. B owns example inputs and expected outputs. Merge these small PRs first.
4. **A starts A1, B starts B1.** The frame reader and crop selector can be built and tested independently. Neither member needs GPU access to begin.

## Balanced workload

| Phase | Member A | Member B | Points each | Integration lead |
|---|---|---|---:|---|
| 5 | Frame ingestion, detection, tracking | Crop selection, embeddings, tracking evaluation | 13 | A |
| 6 | Matching and global assignment | Identity history and evaluation | 10 | B |
| 7 | Worker, jobs and recovery | Database, vector search and API | 13 | A |
| 8 | Camera replay and operations UI | Search, journeys and research UI | 8 | B |
| 9 | Benchmark automation and analysis | Final model adaptation and export | 10 | A |
| 10 | Packaging, architecture and handoff | Independent reproduction, report and presentation | 6 | B |
| **Total** | **60 points** | **60 points** | **60 per member** | **3 phases each** |

Points estimate effort and uncertainty. Each task includes implementation, tests and usage notes. Both review the other member's PRs. Compare actual time and remaining work after every phase. Transfer an unstarted issue if the load becomes uneven. The integration lead coordinates merge order, runs the combined check and writes phase evidence. The other member reproduces the result.

## Git workflow

### Publish the baseline once

Use the existing worktree for this step. If the baseline is already merged, skip to the daily workflow. Creating a branch here preserves the current local edits.

```powershell
git status --short --branch
git fetch origin
git switch -c feature/phase4-shared-baseline
git diff --stat
git ls-files --others --exclude-standard
git add -p
# Also add reviewed new files by exact path. Example below.
git add -- app/reid/encoder.py
# Repeat for every reviewed new file before committing.
git diff --cached --name-status
git diff --cached --check
git status --short
```

Check the staged list for all required source, configs, tests, requirements, locks and documentation. Include this plan. Exclude unrelated changes, secrets and private artifacts. Verify that app/datasets, app/reid, app/topology and scripts/evaluation are present. Then publish the branch.

```powershell
git commit -m "feat: share frozen retrieval and topology baseline"
git push -u origin feature/phase4-shared-baseline
```

A opens a PR to main. B checks the files and runs the unit suite in a clean checkout, then approves and squash-merges. Both members pull the merged main. No dependency on ProjectDemo1.

### Everyday push and pull

Use separate clones. One issue, one owner, one short-lived branch, one PR. Start from a clean working tree. Do not switch branches with unrelated unfinished work.

```powershell
git switch main
git pull --ff-only origin main
# A runs this in A's clone
git switch -c feature/p5-a1-frame-reader
# B instead runs the following in B's clone
# git switch -c feature/p5-b1-crop-selector
```

For later tasks use feature/p6-a4-candidates, feature/p6-b4-history and the same naming pattern. Use docs/ for documentation-only issues.

```powershell
git status --short
git add -p
# Add new files explicitly with git add -- path/to/file
git diff --cached --check
git diff --cached --stat
git commit -m "feat: implement assigned component"
git fetch origin
git merge origin/main
# Resolve any conflicts with the file owner before continuing.
.venv-main/Scripts/python.exe -m pytest tests/unit -q
git push -u origin HEAD
```

Open a PR targeting main. Include the issue number, dependencies, changed interfaces, test commands, actual output, known limitations and next handoff. Request the other member's review. If main changes while the PR is open, merge origin/main into the feature branch and retest. Use GitHub squash merge after approval. Do not push directly to main or edit the other person's branch.

```powershell
# After the PR merges
git switch main
git pull --ff-only origin main
git fetch --prune origin
git log -1 --oneline
```

If a fast-forward pull fails, inspect git log --oneline --left-right main...origin/main together. Preserve both members' work. For conflicts, inspect git status, resolve the affected files with the owner, stage the resolved paths and run git merge --continue. Use git merge --abort to return to the pre-merge state if needed. Avoid force pushes and destructive resets.

### Setup and data boundaries

Follow the [Phase 0 setup](scout_foundation_and_evaluation.md), [SCOUT pilot](scout_pilot.md), [appearance benchmark](appearance_baseline.md) and [Phase 4 report](camera_geometry_and_timing.md).

```powershell
# First setup on each Windows development machine
uv venv --python 3.11 .venv-main
uv pip install --python .venv-main/Scripts/python.exe -r requirements-main.lock
uv pip check --python .venv-main/Scripts/python.exe
.venv-main/Scripts/python.exe -m pytest tests/unit -q
```

The main lock covers CPU tests and the application. Real inference also requires a compatible worker environment with PyTorch, torchvision, YOLO, ByteTrack, the pinned CLIP-ReID checkout and verified weights. A records worker versions and B maintains the dependency files. Configure SCOUT_ROOT locally. Never hard-code a drive letter.

- Keep the deployed encoder frozen through Phase 8. Member B owns the separate [SCOUT fine-tuning experiment](../../../docs/guides/clipreid_finetuning.md). Do not upload the older mixed ZIP. The sealed test and reserved faculty examples stay separate.
- Never commit raw frames, crops, labels, credentials, weights, private archives, embeddings or generated reports. Share permitted aggregate results, hashes and commands in PRs.
- If only one person has the SSD, they run the real-data checks from the integrated SHA. The other person develops against synthetic fixtures and reviews aggregate evidence. No restricted media transfer is needed.
- The previous annotated protocol used 187 queries. Appearance Rank-1 was 74.33% and pair timing reached 80.75%. Use these only to check the unchanged annotated protocol. Automatic detection and tracking need separate results.

## File ownership

| Area | Primary editor | Coordination |
|---|---|---|
| app/pipeline, app/detection, app/tracking, app/association, scripts/processing | A | B consumes versioned outputs |
| app/processing, app/reid, app/identity, app/evaluation, scripts/evaluation | B | A imports the agreed functions |
| app/storage, app/api, alembic, database configs | B | B serializes migrations and checks a single head |
| app/core/contracts.py, worker clients and Docker | A | B reviews field changes before merge |
| app/ui/streamlit_app.py and replay pages | A | B owns separate search and comparison pages |
| Requirements, locks, CI and central roadmap | B | A requests dependencies in the issue |
| Component tests and guides | Implementer | Separate test files per feature. B owns common fixtures |
| Phase reports | Integration lead | One report per phase. B links it from plan 08 |

If both people need to change a shared interface, merge the smallest additive contract change first. Both branches then pull the change through origin/main. Do not reformat unrelated files or generate competing migrations.

## Shared contracts before Phase 5

These are proposed contracts to implement. A writes typed serializable records in app/core/contracts.py. B creates matching cases under tests/fixtures/synthetic/. Both review one complete example before merging.

| Record | Fields and invariants |
|---|---|
| Run | schema_version, run_id, sequence, cameras, model and config hashes, status |
| Frame | run_id, video_id, camera_id, frame_index, timestamp_us, source_ref, original dimensions |
| Detection | frame key, xyxy box in original pixels, confidence, person class |
| Tracklet | run, video, camera, local ID, segment, ordered observations, start and end |
| Observation | observation_id, tracklet key, frame, crop_ref, clipped box, quality and reason |
| Descriptor | tracklet key, encoder version, preprocessing version, dimension, unit vector, observation IDs |
| Decision | canonical pair, chronological direction, graph version, component scores, action and reason |
| Identity | run-scoped anonymous ID, unique tracklet memberships, chronological history |

Use zero-based frames and half-open boxes. Store integer microseconds relative to a common sequence origin and preserve original time metadata. Convert to seconds once at the Phase 4 scoring boundary. Never mix local IDs across runs, cameras or videos. Keep scoring labels out of runtime records.

**First fixture** — three synthetic cameras, two people, one distractor, simultaneous views, a delayed handoff, an empty frame, a reused track ID and an impossible transition. Provide mock unit vectors and separate evaluator-only labels. Test round trips, missing timestamps, duplicate keys, bad boxes, invalid vectors and cross-run references.

## Phase 5 — Automatic camera processing

**Round 1. Work against synthetic frames.**

- [x] **A1 · 3 pts · Frame reader.** Implement app/pipeline/ingestion.py for SCOUT JPEG sequences and recorded video. Sort numeric frame IDs, map calibration device names to timestamps, preserve offsets and handle dropped or corrupt frames. Test variable FPS and consistent timestamps across cameras.
- [x] **B1 · 3 pts · Crop selector.** Implement app/processing/selection.py. Clip boxes, reject empty crops, score confidence, visibility and size, and select up to three distinct time-spaced observations. Explain exclusion reasons. Test short tracks, ties, clipped bodies and missing frames.

**Round 2. Exchange tracklet examples.**

- [x] **A2 · 5 pts · Detector and tracker.** Add configurable YOLOv8 person detection and one independent ByteTrack instance per camera stream. Preserve original box coordinates. Advance on empty frames, handle occlusion and close tracks on timeout or end of input. Produce a synthetic tracklet file for B.
- [x] **B2 · 5 pts · Descriptor extraction.** Reuse app/reid/encoder.py and the normalized mean descriptor in app/reid/search.py. Batch selected crops, cache by run and model, validate finite 1,280-dimensional unit vectors and handle tracks with no usable crop. Start with a mock encoder and verify against real frozen weights.

**Round 3. Integrate processing and evaluation.**

- [x] **A3 · 5 pts · Pipeline runner.** Replace scripts/processing/run_pipeline.py with a CLI accepting cameras, frame range, run ID, output directory and model config. Call A1–A2 and B1–B2. Bound memory through streaming or a second decoding pass. Record throughput, peak RAM, skipped frames and failures. The runner must work without labels.
- [x] **B3 · 5 pts · Tracking evaluator.** Implement scripts/evaluation/evaluate_tracking.py. Freeze ignore rules, frame alignment and box matching. Report precision, recall, AP50, IDF1, HOTA, MOTA, fragmentation and switches per camera. Verify perfect, missed, duplicate and switched-ID predictions on hand-calculated cases.

**Gate 5 — A leads.** Run synthetic cases first. Then test sequence 1 cameras 1 and 2 for overlap and cameras 0 and 6 over a longer interval for separation. Use only the validation window [7800, 9600). Verify actual positive coverage before claiming a handoff. Expand to cameras 0–7. One command must produce tracks, crops and descriptors without annotation access. A separate command must score the outputs. Save the exact invocation, counts and performance in archive/project-history/planning/automatic_tracking_results.md.

## Phase 6 — Anonymous global identities

**Round 1. Define decisions and histories.**

- [x] **A4 · 3 pts · Candidates.** Generate each eligible unordered pair once. Preserve chronological direction. Reuse app/topology/scoring.py with appearance, generic time, adjacency, pair timing and combined variants. Reject incompatible runs and encoder versions.
- [x] **B4 · 3 pts · Histories.** Implement app/identity/ using mock memberships. Order observations deterministically by time and key. Return camera, crop, scores, explanations, alternatives and singleton journeys. Never return evaluation IDs.

**Round 2. Build independent algorithms.**

- [x] **A5 · 5 pts · Assignment.** Resolve competing links before persisting identities. Allow simultaneous overlap across compatible cameras. Prevent contradictory same-camera assignments and transitive conflicts. Keep ambiguous cases unmatched. Test shuffled inputs, lookalikes, ties, repeated execution and three-camera conflicts.
- [x] **B5 · 5 pts · Identity evaluation.** Match predicted tracks to references in the evaluator only. Document penalties for unmatched tracks. Measure pairwise precision, recall, F1, false merges, splits, purity, completeness, consistency and end-to-end assignment F1. Test known outcomes and optimal label mapping.

**Round 3. Compare results.**

- [x] **A6 · 2 pts · Association CLI.** Export canonical decisions and memberships. Verify repeat runs preserve equivalent memberships independently of generated UUIDs.
- [x] **B6 · 2 pts · Failure analysis.** Compare appearance and timing on identical automatic tracks. Include corrections, regressions, missing times, unknown routes and per-camera-pair support. Keep annotated results separate.

**Gate 6 — B leads.** Every tracklet has exactly one current identity, including singletons. Replays are stable and each link has evidence. Record archive/project-history/planning/global_identity_resolution.md. Do not tune thresholds on SCOUT.

## Phase 7 — Database, API and execution

**Shared kickoff.** B publishes request and response examples for registration, jobs, ingestion, search, histories, topology and evaluation. Both agree on pagination, idempotency keys, error codes, run IDs and model compatibility. A can mock HTTP immediately.

- [x] **A7 · 3 pts · API client.** Implement worker and UI clients with typed responses, bounded retries, timeouts and clear errors. Test mock responses, invalid payloads and interrupted connections.
- [x] **B7 · 5 pts · Database.** Build reviewed Alembic migrations for sources, runs, run-video membership, tracks, observations, versioned vectors, graph metadata, decisions, identity links and evaluations. Enforce uniqueness and relationships. Test blank setup and upgrade from a disposable foundation database.
- [x] **A8 · 5 pts · Jobs.** Connect the Phase 5 and 6 commands. Implement pending, running, failed and complete states, per-run output directories, progress and checkpoint boundaries. Workers use FastAPI for persistent data.
- [x] **B8 · 5 pts · FastAPI.** Implement versioned routers and service transactions. Validate camera exclusions, dimensions, model versions, chronological order and run isolation. Publish OpenAPI examples and meaningful error responses.
- [x] **A9 · 5 pts · Recovery.** Integrate Docker health checks, native workers, safe retries and end-to-end smoke commands. Verify interrupted execution, two independent runs and a service restart without duplication.
- [x] **B9 · 3 pts · Database tests and CI.** Compare pgvector rankings with exact cosine search. Cover rollback, duplicate ingestion, wrong vector size, empty search and restore. Add CPU tests and disposable PostgreSQL integration checks to CI.

[Phase 7 results](storage_and_api_results.md) and [execution guide](../../../docs/guides/local_execution_and_api.md).

**Gate 7 — A leads.** Merge API contracts before clients, migrations before database-backed routers, and live integration last. Restart services and retrieve both runs independently through the API. B confirms one migration head. Never clear a shared database to make a test pass. Record archive/project-history/planning/storage_and_api_results.md.

## Phase 8 — Faculty application

- [ ] **A10 · 5 pts · Replay.** Build the Streamlit shell, run selector, progress, error handling and synchronized camera replay. Overlay boxes, local and global IDs, consistent colours and timestamps. Bound cached frames.
- [ ] **B10 · 5 pts · Search and research pages.** Implement person selection, ranked matches, ordered journeys, candidate scores, topology visualization and side-by-side comparisons. Build against mock API responses first.
- [ ] **A11 · 3 pts · Demo integration.** Register B's pages, implement offline replay and label recorded versus live output. Test missing media, no matches, service interruptions and restart on the presentation machine.
- [ ] **B11 · 3 pts · Faculty walkthrough.** Prepare reserved examples with a success, failure and ambiguous case. Check navigation, timing and readability. Keep scoring labels hidden during inference.

**Gate 8 — B leads.** B rehearses startup, processing, search, journey inspection and comparison. A repeats without code edits or manual correction. Freeze the working application before integrating a new model. Record archive/project-history/planning/scout_demo_review.md.

## Phase 9 — Final model adaptation and sealed evaluation

Use the [private Linux GPU quick start](../../../docs/guides/clipreid_gpu_walkthrough.md) on an authorized rental or local machine. Member B owns training. Member A keeps the frozen baseline and handles validation integration.

- [ ] **B12 · 3 pts · Runtime preflight.** Verify training support, SCOUT adapter, identity-disjoint validation, CUDA backward pass, peak memory, checkpoint recovery and export. Bind caches to model and manifest hashes.
- [ ] **A12 · 3 pts · Protocol.** Freeze eligible pairs, query and gallery rules, scoring code, resource limits, targets, uncertainty methods and comparisons. Validate against fixtures and archived development outputs.
- [ ] **B13 · 5 pts · Adaptation.** Learn prompts on the 301 SCOUT training IDs. Verify gradients and resume. Fine-tune the image encoder separately. Select using the 42 validation IDs and preserve the original frozen checkpoint.
- [ ] **A13 · 5 pts · Benchmark automation.** Implement E1–E6 from plan 08 with interchangeable encoders. Include appearance, generic time, adjacency, timing, combined and automatic-track comparisons. Use identical inputs within comparisons, count rejected positives and report support, uncertainty, latency and memory.
- [ ] **A14 · 2 pts · Model export.** Export checksum, preprocessing contract, model card and training logs. Verify fresh-process inference, compatible dimensions and equivalent embeddings. Use separate cache namespaces.
- [ ] **B14 · 2 pts · Final analysis.** After joint approval of the exact SHA, weights, manifests, graph and thresholds, run the prespecified sealed evaluation once. Report scripted journey success, ablations, failure cases and limitations.

**Gate 9 — A leads.** Both review the experiment register and comparison with the frozen system. If training access is unresolved, A can finish the frozen benchmark harness while B investigates runtime support. Keep the adaptation task open and preserve sealed data until the comparison plan is settled. Record archive/project-history/planning/phase_9_results.md.

## Phase 10 — Release and submission

- [ ] **A15 · 3 pts · Packaging.** Package setup, dependency locks, Docker Compose, migrations, model retrieval, run instructions, backup and troubleshooting. Scan release content for secrets and private assets.
- [ ] **B15 · 3 pts · Research report.** Complete the dataset protocol, attribution, comparison tables, error analysis, limitations, presentation and demonstration script.
- [ ] **A16 · 3 pts · Technical handoff.** Finalize architecture diagrams, ER diagram, algorithm pseudocode, release manifest and artifact hashes. Resolve blockers discovered in independent reproduction.
- [ ] **B16 · 3 pts · Reproduction.** On a second clean machine reproduce setup, unit and integration tests, inference, metric regeneration and the full demonstration. Check permitted offline backup materials.

**Gate 10 — B leads.** Both sign off on the reviewed commit. B coordinates the release tag, authorized submission and receipt. Record archive/project-history/planning/phase_10_results.md. Keep restricted assets in approved private storage.

## Handoff register

The integration lead records PR links, SHA, input partition, configuration hashes, commands, test counts, known failures and reviewer. B updates the central checklist after independent verification. When blocked, record the exact dependency and the independent task each person can continue.

| Phase | A PRs | B PRs | Integrated SHA | Evidence and review date | Status |
|---|---|---|---|---|---|
| Baseline | | | | | Verify publication |
| 5 | Solo | Solo | Pending | [Results](automatic_tracking_results.md) | Local run verified |
| 6 | | | | | Needs predicted tracks |
| 7 | | | | | API planning can start early |
| 8 | | | | | Mockups can start early |
| 9 | | | | | Training split packaged, runtime unconfirmed |
| 10 | | | | | Needs release candidate |

Close each phase only when its acceptance checks and the matching gate in plan 08 pass. Completion requires an independently reproducible application, an honest research comparison, documented decisions on deviations and delivery of the reviewed submission materials.
