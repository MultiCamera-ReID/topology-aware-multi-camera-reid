# PersonReId master roadmap and implementation plan

**You are here — 2 January 2027 — M16, Day 3 completed locally on projectV3.** [Day 3 candidate verification](../guides/scout_rehearsal_benchmark.md#day-3-candidate--workflow-verification--2-january-2027) verified paused playback, selection, locking, sighting review, paired `Map Off` vs `Map On` topology scoring, 3-page PDF export, and cut cold 21-camera retrieval median from `15.000 s` to `2.703 s` (`EDIT-082`).

**Next session** — Start **Day 4** end-to-end 21-camera replay across partial coverage, concurrent indexing, playback and search; close remaining `EDIT-083` garment checks on wider windows; then run **Day 5** (`U7f` human trial, real Edge `125%/150%/200%` zoom, native print, worker interruption and `I3` restore).

[Delivery order](#delivery-order) · [Existing product](#existing-product) · [All 20 product features](#all-20-product-features) · [Current improvement checklist](#m16-operator-improvements) · [Handoff](#resume-here) · [Verification history](#progress-log)

## One-week plan

The proposed target is a tested Windows release candidate for the current investigation workflow. The full roadmap below tracks the remaining product and distribution commitments. A candidate can be demonstrated with documented limits. Final release still requires the applicable acceptance and recovery checks.

| Day | Work | Evidence to keep |
|---|---|---|
| 1 | Confirm the feature list and inventory the converted Sequence 2 files on the HDD. Check the available timestamp mappings, disk budget and installed model fingerprints. Capture baseline queries and start a limited indexing pilot on a separate site. | Record missing inputs and estimate the full run from measured throughput. Start indexing early if the pilot and disk checks pass. Use local clips for development if the drive is unavailable. |
| 2 | Build the highest-priority search improvements. Start with white and red shirts, weak matches, repeated sightings and cases where nobody matches. Check which encoder serves each search mode. | Compare relevant results among the first five, false matches on absent queries and missed matches on labelled development examples. Preserve the original ranking for comparison. |
| 3 | Finish the selected investigation features from paused playback through locking, review, map and export. Include an isolated FAISS experiment only if timing shows vector lookup is a bottleneck. | Save a reproducible build and freeze feature scope. Keep unfinished experiments disabled. |
| 4 | Test that build end to end across the available cameras. Replay text, photo, combined, ambiguous and no-match queries. Check partial coverage, simultaneous indexing, playback and search. | Log time to first searchable footage, result quality, failures, median and p95 latency, RAM and disk usage. Record tested camera count and duration. |
| 5 | Test corrections, saved journeys, map revisions, native PDF printing, real Edge zoom, access, worker interruption and restore. Run an uncoached operator trial. | Record task completion, assistance, errors and reproducible defects. Compare with the earlier U7f failures. |
| 6 | Fix blockers and rerun affected workflows and the regression suite. | Freeze a candidate with its revision, model, index versions, configuration, test results and rollback procedure. |
| 7 | Review the evidence and demonstrate the complete workflow. | Record a release or hold decision, unresolved risks and the supported configuration. Defer packaging if release checks remain open. |

Use the designated rehearsal interval for development. Keep reserved evaluation cases sealed. Do not treat a short clip run as proof of 22-camera capacity. If time runs short, cut optional experiments before cutting regression or recovery checks.

**Retrieval experiment.** Keep [PostgreSQL and pgvector](../decisions/ADRs/0002-postgresql-pgvector.md) as the baseline. Measure query encoding, worker wait, filtered vector lookup and reranking separately. Compare FAISS on the same vectors, model, camera and time filters. Check recall at 20 against exact results, latency, memory, rebuild cost and exclusion of unauthorized or deleted records. Assess clothing relevance separately. A faster lookup alone cannot correct an irrelevant embedding.

## Delivery order

Read down this table for the recommended order. A stage is complete only when its detailed checks below pass. Local verification covers the tested development setup only.

| Order | Stage and status | What the operator gets and what must pass |
|---|---|---|
| 1 | M0–M15, R0–R11, H0–H5 and G1–G4 · Baseline delivered | The archive application and local operator workflows are on the V2 baseline merged into main. The V3 handoff is recorded. Full-site testing remains separate. |
| 2 | M16 I1–I3 · Partly verified | Offline development package and access checks passed locally. Backup, restore and rollback passed on one host. A second operator still needs to install, investigate and restore independently. |
| 3 | U1 - Locally verified - EDIT-065 | Dedicated interactive polling. All 18 search trials returned sightings while indexing. See the [measurement report](../guides/search_during_indexing.md). |
| **4** | U2 verified locally, **U3 full timing open** - EDIT-059 to EDIT-061 | Choose the recording folder, detect cameras and times, enter a shared start for synchronized clips and register together. Reduce the wait and show connection, indexing and first searchable footage separately. |
| 5 | U4 · Locally tested · EDIT-063–064 | Correct invalid dates inline, offer searchable times and show exactly which cameras and intervals will be searched before submitting. |
| 6 | U5 · Locally tested · EDIT-066, EDIT-069 | Rank by query match, distinguish detection confidence and hide weak sightings behind an optional control. Test cutoff behaviour now. Validate the final model threshold at A5. |
| 7 | U7a–e locally tested → [U7f open](OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md) · EDIT-070–081 | Preserve investigation state → protect search constraints → simplify photo selection → clarify registration → improve feedback and layout → repeat browser and human acceptance. |
| 8 | D1 → D2 → D3 and I4 · Open | D1 can start in parallel when the drive is available. Verify inputs, pilot the base model and repeat full-site tests on the updated build. Sign off M16 only after independent I3, U1–U7 and D1–D3 pass. |
| 9 | R12 → R13 · L1–L4 · Planned | Improve English interpretation, compare an optional local language model, then add camera questions, navigation, follow-ups and authorized commands. |
| 10 | R14a → M17a → R14b · A1–A5 · Planned | Measure the current model, test grouping and corrections, fine-tune CLIP-ReID, compare against the base model, select an encoder and calibrate thresholds. R14a can start alongside R12 after M16. |
| 11 | R15 → R16 → R17 · J1–J4 · Planned | After L4 and A5, propose routes, play synchronized journeys, overlay floor plans and save cases with versioned reports and permitted evidence. |
| 12 | R18 → R19 · O1–O4 · Planned | Verify single-server capacity and supported sources, finish the interface and freeze the candidate and evaluation criteria. Capacity measurements can begin after M16. |
| 13 | M17b · F1 → final review → F2 · Planned | Evaluate the frozen build on reserved data. Review errors, optional features and the final UI. Approve or hold the release before packaging. |
| 14 | F3a–F3e → F4 · Planned · EDIT-062 | Build Windows, macOS and Linux installers last. Verify guided administrator creation, upgrades, offline use, recovery and rollback on each supported platform before release. |

**Data needed at each point.** Use the local eight-camera archive for U1–U7. For D1–D3 the current plan specifies 22 Sequence 2 cameras (0, 2 and 5–24). Use the rehearsal interval for development and keep independent cases sealed. M17a uses Sequence 1 identities split into 301 training, 42 validation and 48 held out. F1 uses the held-out retrieval lists and reserved Sequence 2 cases. Do not tune on either final test set.

## Existing product

These capabilities are available in the development baseline. Later rows refine earlier decisions. For example, the normal search path now uses prepared footage and does not start indexing on demand.

| Earlier work | Features already available | Remaining checks or improvements |
|---|---|---|
| M0–M15 | Archive catalogue, video processing, tracking, appearance and text indexes, camera relationships, search and investigation foundations | M16 operational readiness and M17 model evidence remain open. |
| R0–R6 · EDIT-001–011 | PersonReId navigation, archive registration, camera names and locations, synchronized playback, Coverage, Search, History, visual map editing, optional map suggestions, storage controls, locking and journey export | U1–U6 address problems found during everyday use. |
| R7a–R7e | Conversion tools, archive checks, indexing measurements, investigation rehearsal and reporting on local footage | D1–D3 qualify the larger archive. |
| R8 · EDIT-012–019 | Preserve work between tabs, automatic indexing, per-camera controls, safe rebuilds, separate map saving and search activation, suggestion history and journey review | Repeat at 22-camera scale. |
| R9 and follow-up · EDIT-020–027 | Text, image and combined search, simpler Setup and Storage, map tools, photo timeout recovery, clearer coverage and indexing status | U1 covers the newly observed shared-worker failure. |
| R10 · EDIT-028–040 | Search from paused playback, saved reviews, history lookup, camera grid, map editing guidance, navigation, accessible feedback and storage cleanup | U4–U7 revisit the search and investigation experience. |
| R11 · EDIT-041–058 | Browser storage recovery, site classification, playback, crop selection, time and camera parsing, exclusions, garment descriptions, unsupported requests, ordering and follow-up corrections | English patterns have limits. L1–L4 extend interpretation and actions. |

## All 20 product features

Each row connects the current capability to its remaining implementation. “Available” means the named part exists. It does not imply that the full feature has passed release testing. The [feature catalogue](../guides/FINAL_PRODUCT_FEATURES.md#feature-catalogue) contains the scenarios and detailed acceptance criteria.

| Feature | Available today | Remaining work and stage |
|---|---|---|
| FP-001 · English understanding | Rules, clarifications and time and location parsing | L1–L2 compare a local LLM fallback on unfamiliar prompts. Retain offline rules if it fails quality or resource checks. |
| FP-002 · Best match and route | Ranked observations and manual lock | U5 verifies ordering. A5 and J1 suggest a reference and provisional journey only with sufficient evidence. |
| FP-003 · Universal search and control | Separate task screens | L3–L4 answer “Which cameras are near the library?”, list cameras with sightings, open views and confirm actions like starting indexing. |
| FP-004 · Follow-up investigation | Scope inheritance and corrections | L3–L4 and J3 handle “lock the second one”, undo, branching and safe resume. |
| FP-005 · Person groups | Individual tracks and associations | A2–A5 group repeated sightings into person cards and allow correction of wrong merges or splits. |
| FP-006 · Operator feedback | Accept and reject journey sightings | U6 and A2–A5 add rapid review, uncertain decisions, undo and investigation-specific reranking. |
| FP-007 · Multiple reference photos | Single photo with optional text | A2–A5 combine angles and warn about inconsistent or poor references. |
| FP-008 · Journey playback | Synchronized cameras and individual evidence playback | J2 adds continuous journey playback, visit controls, speed and surrounding footage. |
| FP-009 · Camera relationships | Operator graph and topology-aware ranking | J1 compares map on and off, travel times, overlaps, floors, blind spots and alternate routes. |
| FP-010 · Floor plans | Camera graph layout | U6 reuses the graph. J2 adds actual floor plans, multiple floors, camera direction and coverage overlays. |
| FP-011 · Match explanations | Similarity and detector details | U5, A5 and J1 explain competing matches, quality, route evidence and uncertainty. |
| FP-012 · Cases | History and saved journey reviews | J3 links searches, people, notes, bookmarks and branches into reopenable cases. |
| FP-013 · Evidence export | Reviewed journey reports and map output | U6 prints both maps. J4 adds versioned reports, structured exports, permitted clips and journey video. |
| FP-014 · Search guidance | Scope clarification and coverage warnings | U4, L3 and A5 explain weak results and offer a better photo, adjusted time range or nearby cameras. |
| FP-015 · System health | Separate search polling, indexing status, coverage and storage controls | U3 and O1 measure delays and add diagnostics, prioritization, resource estimates and missing or corrupt footage warnings. |
| FP-016 · Model management | Versioned processing and model configuration | A1–A5 compare, import, activate and roll back encoders with a separate compatible index. |
| FP-017 · Access and recovery | Local roles, permissions, access logs and tested single-host restore | I3–I4, L4, J4 and F3 verify recovery, command and export permissions, retention and first-run security. |
| FP-018 · Everyday interface | Seven main tabs and preserved work | U2–U7 improve the existing screens. O3 adds overview, assistant, cases, health, themes, shortcuts, full screen and recent work. F3 completes onboarding. |
| FP-019 · Recording sources | Mounted recording folders | U2 and O2 qualify external drives and NAS. RTSP, ONVIF and vendor connectors are optional extensions requiring authorized access and separate tests. |
| FP-020 · Evaluation | Local fixtures, timings and regression reports | A1, O1, O4 and F1 measure retrieval, topology, language, latency and capacity under documented conditions. |

Use this file first on any machine. It owns **sequence, progress and handoff** across `projectV2`, `main` and `projectV3`. The [feature catalogue](../guides/FINAL_PRODUCT_FEATURES.md) owns FP-001–020 behaviour and acceptance criteria. The [revised roadmap](archive_platform_implementation_plan.md) retains earlier decisions and technical detail. If older documents disagree about order, use this tracker.

## Resume here

| Field | Last recorded state · 1 January 2027 |
|---|---|
| Integration baseline | U2 833dc44 integrated into main and projectV3. Continue on projectV3. |
| **Current work** | Day 3 verified locally on `projectV3` (`536` unit tests + `5` Node tests + `tsc` clean; 21-camera paused-frame, lock, batch sighting review, paired `Map Off` vs `Map On` topology ranking, 3-page PDF export, and `5.5x` cold search speedup in `artifacts/qa/day3-candidate`). U7 human trial and full 22-camera acceptance remain open. |
| **First action** | Freeze `day3-candidate` (and optionally promote it to port `5239`), then start **Day 4** end-to-end 21-camera replay (text, photo, combined, ambiguous, no-match, partial coverage, concurrent indexing). |
| **Next implementation** | Complete Day 4–5 validation (`EDIT-083` wider-window labels, [U7f human trial](OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md#u7f-retest-record), real Edge zoom, native print, [U3 recovery](../guides/connection_readiness.md), U4, and second-machine `I3`). |
| Open gates | Independent I3, U3, U4, U7 and D1 through D3 before I4. Full-site verification needs the external drive. |
| Protect | Leave the primary deployment (`personreid_r0`), original recordings, working indexes and reserved evaluation data intact. Use isolated copies for tests and migrations. |

### How to keep the plan current

Each checkbox is an independently resumable task. Use its bold ID in commits, issues and test reports. Check it only when the stated evidence exists. For partial work record the last passing case and exact next command or action below. A blocked task stays unchecked. Record an optional feature as deferred with a reason and a tested fallback.

1. At the start, read **Resume here**, the latest log entry and the relevant linked stage. Check Git before editing. Preserve unrelated changes.
   Keep the opening status, delivery order and affected feature rows consistent with the checklist. Move verified capabilities into the current column and retain outstanding acceptance checks in the remaining work column.
2. After each meaningful update, including interruptions, update the checklist, resume table and append a log entry. Record failures and outstanding manual checks. Link a tracked, sanitized report for substantial runs. Keep failed attempts in the history.
3. Commit the implementation with its tests and tracking changes when authorized. Refer to the tested parent and task ID until the resulting hash is available. Record that hash at the next update. A documentation-only change can point to the exact tested application revision.
4. Before switching machines, verify the receiving machine can retrieve all required commits. Local commits and untracked files do not travel with a clone. Use an authorized remote or a private Git bundle. Transfer required data and configuration separately.

## Implementation sequence

Work down this list by default. The dependency notes identify work that can proceed during a delay. Complete each stage's linked feature tests as well as the checks below. Keep the base encoder through M16. Search must create **zero video-processing jobs**, including follow-ups, replay and journeys.

### 1. Finish the current candidate

Baseline records cover M0–M15 and R0–R8 including [R8h-local](../../archive/project-history/architecture/operator_rehearsal.md), R9a–g and R10a–j. Local results do not establish full-site performance.

- [x] **H0 · R11g checkpoint.** Committed R11g code/tests as `c077c9b` and release/feature documentation as `f7d855c` on `projectV2` (`273 passed, 3 skipped`, web build & `git diff --check` clean; push intentionally deferred).
- [x] **H1 · R11h fixtures.** Created frozen `tests/fixtures/search_prompt_matrix.json` (`165` standalone, `20` conversations, `12` `OBS` probes, `62` original submission flags, `32` unseen prompts) and `tests/unit/test_search_matrix.py`.
- [x] **H2 · R11h search.** Strengthened harness assertions (`tests/unit/test_search_matrix.py`, `11` negative tests), fixed accessory/negative-carry/spelled-camera/colour-pairing/route-clarification/follow-up scope & `Update proposal` bugs, and replayed `165` standalone (`162 PASS / 1 PARTIAL / 2 FAIL` — all 3 documented outdated expectations or unsupported model limits, 51 direct + 1 paused + 15 approved reductions = 67 retrieved, `0` scope leaks, `0` indexing jobs, `0` `500`s), `20` conversations (`19 PASS / 1 FAIL` — `CONV-017` outdated matrix field; `CONV-008` & `CONV-019` PASS), `32/32` unseen, `26/26` fresh generalization cases, `12 OBS` probes, isolated Map-ON/lifecycle/unavailable checks (`test_r11h_map_qa`), and `12/12` post-fix warm D-01 trials. See [R11h report](../../archive/project-history/reports/search_and_operator_regression_report.md).
- [x] **H3 · R11h reliability.** Passed `24/24` D-01 cold+warm trials (`0` `503`s, `0` hangs >60 s), 7-tab desktop/mobile/short-desktop/touch/blocked-storage/restricted-403 UI suite, `4/4` DB integration tests (`test_r11a_qa`), `0029<->0030` migration rehearsal, model fingerprints & 8 source MP4 SHA-256 checksums, plus all stage Edge suites (`coverage_browser.py` updated for `EDIT-040` label & drawer; `workspace_navigation_browser.py` passed `2/2` standalone after an initial load timeout). The project owner manually verified actual 200% browser zoom on the R11h candidate.
- [x] **H4 / R9h.** Technical checks passed and the owner confirmed UI testing, independent operator testing and final approval. See [local release acceptance](LOCAL_RELEASE_ACCEPTANCE.md).
- [x] **H5 / R10k.** Technical checks passed and the owner confirmed UI testing, independent operator testing and final approval. See [local release acceptance](LOCAL_RELEASE_ACCEPTANCE.md).

**Stop conditions.** Any silent scope expansion, inverted exclusion, unauthorized evidence, unapproved omission, duplicate execution or unexplained eligible retrieval failure blocks acceptance. Log skipped and unavailable checks explicitly.

### Git handoff before M16

Finish H0-H5 and the pre-merge repository cleanup on `projectV2`. This checkpoint requires repository access. The external drive is only needed for the separate full-site checks. Record each step in the progress log so another machine can pick up a partial handoff.

- [x] **G1 - Freeze V2.** Resolve local blockers, commit the reviewed R11h fixes and acceptance evidence, and confirm a clean working tree. Fetch the remote branches and tags. Compare `origin/main` and `origin/projectV2` with the accepted revision. Reconcile unexpected changes and repeat affected checks. Push any remaining approved V2 commits and verify the remote head.
- [x] **G2 - Integrate into main.** Open a pull request from `projectV2` into `main`. Include H1-H5 evidence, outstanding full-site checks and the previous main revision for rollback. Review the diff and require passing CI. Merge with history preserved. Fetch again, confirm the accepted revision is an ancestor of `origin/main` and verify the merged build. Record the PR, CI result and merge revision.
- [x] **G3 - Mark the baseline.** Create and publish an annotated tag on the verified main revision. Use `v2.0.0-rc.1` while full-site qualification is pending, or the next unused RC number. Reserve `v2.0.0` for the exact qualified V2 revision. Verify the remote tag target. Keep `projectV2` for history and never move an existing release tag.
- [x] **G4 - Start V3.** Create `projectV3` from that verified main revision, publish it with upstream tracking and verify the remote starting hash. If the branch already exists, inspect its history before resuming. Update **Resume here** with the active branch, tag, hashes and next task I1. Verify a clean checkout can retrieve the handoff.

**Handoff record.** `origin/projectV2` is at `5a9a1c7` and `origin/main` is at merge `59306b8` (previous main `a34c15a`). The owner published the direct merge. A pull request and hosted CI result were not verified. The accepted V2 tree passed local verification before the merge. GitHub and a clean clone confirmed that the annotated tag resolves to `59306b8` and that `projectV3` starts there with the handoff commit `165dda1`.

**During V3.** Use short-lived branches from `projectV3` for significant changes, for example `feature/m16-installation` or `fix/search-retry`. Review and test each change before merging into `projectV3`. Commit and push reviewed checkpoints when authorized. Periodically integrate verified milestones into `main` via PR and sync the result back into `projectV3`. Keep incomplete features isolated. Never force-push shared branches.

### 2. M16 installation, access and recovery · FP-015, FP-017

Start on `projectV3` after H0-H5 and G1-G4 pass. Use the [M16 requirements](archive_platform_implementation_plan.md#m16--installation-access-and-recovery).

- [x] **I1 · Package.** Pin dependencies, model fingerprints, migrations and worker startup. Check disk, archive access and service health. Demonstrate clean offline startup with installed assets and an upgrade preserving existing sites and configuration.
- [x] **I2 · Access.** Enforce roles, site and camera restrictions in UI and API, including workers, exports, storage and map changes. Verify direct denials, audit records, sign-out and temporary photo expiry.
- [ ] **I3 · Recovery.** Restore an isolated backup including layouts, settings, evidence and reviews. Reconcile external recordings. Rehearse interrupted indexing, missing drive, low disk and rollback. A second operator must install, investigate and restore from the guide. Record the local candidate and recovery times.
  - Local backup, restore, interrupted job retry and rollback passed. See [recovery results](../guides/local_recovery.md#local-rehearsal). Keep open for independent acceptance.
- [ ] **I4 · Full-site sign-off.** Require I1–I3, U1–U7 and D1–D3 on the qualified version. Record the exact supported configuration and remaining limits. Repeat affected checks after fixes.

M16 ends at I4. Keep the development launcher and portability checks during feature work. No installer builds are required for M16, R12 onwards or M17. Build distributable setup files only in F3.

#### M16 operator improvements

Use [EDIT-059 through EDIT-069](../guides/EDIT.md#m16-operator-findings) as the acceptance criteria for this batch. This is planned work. Use isolated Sequence 1 cameras 0–7 for local testing. Keep production indexes, reviews and reserved evaluation footage intact. The U stages do not require the full dataset, a trained model or distributable installers.

- [x] **U1 · Search during indexing · EDIT-065.** Reproduce the five-second pickup failure with the white-shirt query while each indexing stage runs and during pause. Measure time to pickup, time to results, memory and indexing throughput before and after the fix. Compare a dedicated query worker with bounded indexing work. Require successful text, photo and combined results during indexing, no missed pickups in the repeat test, continued indexing progress and clear offline recovery. Record the tested load. See [local evidence](../guides/search_during_indexing.md).
- [x] **U2 · Connect cameras together · EDIT-059, EDIT-060.** [Verified locally](../guides/local_installation.md#connect-synchronized-recordings) with restricted folder selection, shared and individual times, exclusions, one eight-camera import and a duplicate-free rescan.
- [ ] **U3 · Connection and readiness · EDIT-061.** After U1 and U2, compare the same eight files against the original timings. Measure full connection, first searchable segment and full indexing separately. Verify partial search, progress after leaving Setup, pause and resume, stalled worker recovery and no premature readiness.
- [ ] **U4 · Search form and review · EDIT-063, EDIT-064.** [Local tests passed](../guides/search_review.md), operator check pending. Reproduce midnight to midnight, correct to 00:00–00:05 and run the search. Check zero, partial and full coverage, explicit camera choices, scope preservation and visible errors on desktop and mobile.
- [x] **U5 · Ranking and candidate controls · EDIT-066, EDIT-069.** [Local evidence](../guides/sighting_review.md). After U4, compare API and visible ordering across cameras and pages. Separate match score from detection confidence. Test the reversible cutoff with fixtures, including three qualifying sightings out of 30, none and more than 30. Keep weaker candidates accessible. Use a provisional default only with validation evidence. Defer final calibration to A5.
- [x] **U6 · Review and print journeys · EDIT-067, EDIT-068.** [Local verification](../guides/journey_review.md). After U5, time a 30-sighting grid review with zoom, multi-select and undo. Check saved decisions against the chronological diagram and the operator's saved map, including repeat visits, gaps and missing layouts. Verify both maps in print and PDF. Repeat with integrated journeys at J1–J4.
- [ ] **U7 · Local operator acceptance.** After U1–U6, have a first-time operator connect, search while indexing, lock, review, save and print without coaching. Record assistance, errors, timings and the tested revision. Repeat affected I3 recovery checks. Carry the same scenarios into D3 before I4.

Track [U7a through U7f](OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md) individually. Record the tested revision, remaining issues and next action in the progress log after each stage. Only close U7 after [independent operator evidence](../guides/operator_acceptance.md).

For independent I3 acceptance, a second operator follows the [installation](../guides/local_installation.md) and [recovery](../guides/local_recovery.md) guides offline on another supported Windows machine. Keep this separate from U7. Record elapsed times, errors and assistance.

New findings start at EDIT-070. Assign each to a stage and update Resume here if it changes the next task. Reopen only affected checks. Keep installer onboarding at F3 and model-specific acceptance at A5.

#### Drive lane · start inventory whenever the archive arrives

- [ ] **D1 · Verify inputs.** Follow the [SCOUT data plan](../guides/scout_dataset_split.md) and [conversion guide](../guides/scout_frames_to_video.md). Verify Sequence 2 cameras 0, 2 and 5–24 (22), frames 0–11959, timing, checksums, gaps and free space. Preserve originals. Rehearse on frames 10500–11959. Keep independent cases from 0–10499 sealed for M17b.
- [ ] **D2 · R7 full.** On a separate site, use the base model and a limited pilot before scaling. Measure processing time and derived bytes per camera-minute, temporary storage and rollback space. Complete [capacity checks](../../archive/project-history/architecture/scout_indexing_capacity.md) and [R7 rehearsal](../../archive/project-history/architecture/scout_showcase_rehearsal.md). Separate operational measurements from accuracy review.
- [ ] **D3 · Full regression.** Complete R8h-full and R9/R10/R11 full-site checks on the candidate. Measure real simultaneous playback, indexing, search under load, map and journey review, exports, disconnect and restore. Record actual channels, hardware, coverage and failures.

If the drive is late, continue I3 and U1–U7 locally. Prepare parser fixtures, interface prototypes, evaluation scripts and capacity tooling locally. Keep I4, training and final evaluation open. Simulated cameras establish layout behaviour only.

### 3. R12 and R13 · language and universal search

After M16, use the [assistant contract and benchmark](../guides/FINAL_PRODUCT_FEATURES.md#r12r13-design-for-the-universal-assistant). R14a and R18 capacity work can run alongside these stages.

- [ ] **L1 · R12 parser contract · FP-001, FP-017.** Define typed intents, allowed actions, unresolved fields, evidence and confirmation rules. Freeze at least 200 labelled English requests including unseen wording. Measure parser-only correctness, clarification, latency and memory.
- [ ] **L2 · R12 optional local LLM.** Compare the same cases with fallback enabled. Test timeouts, invalid proposals, denied actions and contention with indexing. Enable only on measured improvement within budget, zero unauthorized changes and no critical regression. Verify offline parser-only operation either way.
- [ ] **L3 · R13 read paths · FP-003, FP-004, FP-014.** Resolve “cameras near the library”, sightings grouped by camera, missing coverage and follow-ups against authorized services. Test ambiguous names, map off, corrections, stale result order and Back.
- [ ] **L4 · R13 actions · FP-003, FP-004, FP-017.** Preview “begin indexing Camera 3”, bind approval to actor, site, scope and revision, recheck access and execute once. Test replay, denial, expiry, lock, undo and cross-site isolation. Run the catalogue investigation end to end with each supported interpreter.

### 4. R14a → M17a → R14b · retrieval and model selection

- [ ] **A1 · R14a baseline · FP-016, FP-020.** After M16, freeze development examples, base fingerprint, candidate pool, metrics and resource measurements. Measure text, photo and combined retrieval separately. Include absent persons and similar clothing.
- [ ] **A2 · R14a prototypes · FP-005, FP-006, FP-007.** Add reversible grouping, correction, reranking and multiple temporary references behind switches. Compare against individual tracks and one photo. Record false merges, splits, competing matches and expired references.
- [ ] **A3 · M17a training · FP-016.** Require I4 and A1–A2. Verify the [fine-tuning manifests](../guides/scout_clipreid_training_plan.md). Train on the fixed 301 Sequence 1 training identities. Select using the 42 validation identities. Keep 48 held-out identities sealed. Record seeds, preprocessing, hashes, validation results and the base or tuned decision.
- [ ] **A4 · M17a integration.** Import and reload the candidate. Pilot a separate appearance index within disk budget. Recompute dependent associations and suggestions, reject incompatible vectors and demonstrate rollback to the base index. Retain the base if tuning fails qualification.
- [ ] **A5 · R14b calibration · FP-002, FP-005, FP-006, FP-007, FP-011, FP-014.** Freeze operating points for the selected model on development evidence. Test strongest-first order, weak or tied matches, rejection, conflicting photos, undo and explanation provenance. Keep uncertain matches review-only. Never display similarity as identity probability.

  - [ ] **EDIT-066 and EDIT-069.** Calibrate the chosen encoder using validation data. Record the model fingerprint, threshold, false matches, missed sightings and review volume. Repeat strongest-first ordering checks.

### 5. R15–R17 · investigation and evidence

At J1–J4 repeat EDIT-067 and EDIT-068 against saved revisions and exported evidence.

- [ ] **J1 · R15 proposed journeys · FP-002, FP-009, FP-011.** Require L4 and A5. Compare appearance alone with the opted-in published graph on identical tracks. Test clocks, blind spots, overlaps, bad edges and alternate routes. Require operator review, visible gaps and a reproducible map-off baseline.
- [ ] **J2 · R16 playback · FP-008, FP-010.** After J1, synchronize timeline, graph, floor plans and footage. Verify visit navigation, multi-floor positions, full journey playback, measured drift, missing video and fallback without a floor plan.
- [ ] **J3 · R17 cases · FP-004, FP-012.** After J2, persist notes, branches, bookmarks, reviewed visits and version references. Reopen after restart and verify isolation, retention and expired evidence.
- [ ] **J4 · R17 exports · FP-013, FP-017.** Compare reports, map, structured data and permitted media against the selected saved revision. Verify timestamps, omissions, denied access and clear separation of suggested and confirmed evidence.

### 6. R18–R19 · operations and release candidate

- [ ] **O1 · R18 capacity · FP-014, FP-015, FP-020.** Start measurements after M16 and repeat with the integrated product. Measure throughput, queue growth, disk per camera-hour, memory, latency and recovery while searching. Exercise corrupt files, drift, prioritization and storage ceilings. Publish tested limits. Verify partitioned retrieval before promising month-wide searches.
- [ ] **O2 · R18 adapters · FP-019.** Qualify mounted folders, external drives and supported NAS paths. Record read-only access, timestamps, reconnect and duplicate handling per adapter. Qualify optional RTSP, ONVIF or vendor integrations separately or list them as unavailable.
- [ ] **O3 · R19 usability · FP-018.** After R12–R18, test onboarding, overview, cases, health, themes, keyboard, narrow screens, zoom and unsaved navigation. New operators must connect, explain coverage, find, review and export unaided.
- [ ] **O4 · R19 freeze · FP-020.** Close blockers, repeat affected regressions and record build, model, graph, data, hardware and enabled features. Before opening test cases, sign off numerical limits for wrong links, precision, recall, latency, throughput, storage and drift. Freeze prompts, checkpoints, thresholds and comparison scripts.

### 7. M17b and final release

- [ ] **F1 · Independent evaluation.** After O4, run the [sealed protocol](../guides/FINAL_PRODUCT_FEATURES.md#m17-data-calibration-and-release-gates). Compare frozen base and tuned retrieval on identical Sequence 1 lists and system behaviour on reserved Sequence 2 cases. Report Rank-1/5/10, mAP, errors by camera, topology gains and losses, journey corrections, latency and resource costs with denominators.
- [ ] **Final feature and UI review.** After M17b, walk through the complete operator workflow, resolve outstanding feature, usability and performance issues, repeat affected regressions and independent evaluation, then freeze the candidate for packaging.
- [ ] **F2 · Release decision.** Record pass, disable or defer for each FP-001–020 with evidence. Block release if the authorized offline workflow fails. Keep optional automation off when unqualified. Changes informed by test outcomes require fresh independent evidence for a new accuracy claim.
- [ ] **F3 · Package and verify.** After F2 approval, build the Windows, macOS and Linux installers. For each platform record checksums, versions and rollback target. Repeat clean install, upgrade, offline startup, permissions, restore and rollback on the distributable. Verify archive → coverage → indexed search → lock → reviewed journey → export. Reopen affected gates for behavioural changes.
  - [ ] **EDIT-062 · Administrator onboarding.** Verify offline first-account creation without a terminal or manual code, interrupted setup recovery, normal login and preservation of existing accounts on upgrade and restore across all three platforms.

#### Cross-platform installer acceptance

The user downloads one setup file for their operating system, opens it, approves the installation and launches PersonReId from the application menu. The launcher opens the local browser UI. A shared first-run wizard checks service readiness, walks through setup and returns to the last completed step if interrupted.

- [ ] **F3a - Shared runtime.** Retain one application and data schema. Replace the Windows-only worker lock in deployment/local.py with tested platform adapters. Package the required runtimes, model assets and dependencies or provision them through the installer with consent. Include an offline installation path. Require no source checkout, terminal, manual Python environment or manual Docker configuration. Verify CPU inference on each supported architecture.
- [ ] **F3b - Windows.** Signed PersonReId-Setup.exe, Start menu entry and managed startup.
- [ ] **F3c - macOS.** Signed and notarized PersonReId.pkg, Applications launcher and managed startup. Test Apple silicon first. Qualify Intel separately before advertising support.
- [ ] **F3d - Linux.** Signed packages with graphical installation and desktop launcher. Target Ubuntu LTS with a .deb first. Qualify .rpm distributions separately. Document exact supported distributions and versions.
- [ ] **F3e - Platform verification.** Record OS version, architecture, runtime, package hash, signing status and evidence for each build. Require a passing target on every OS family. Keep untested combinations explicitly unsupported.

Apply the following checks independently to each supported target.


- Supply a versioned, signed installer with an integrity manifest, prerequisite and licence checks, and clear guidance for missing assets, insufficient disk and reboot requirements.
- Guide a first-time operator through installation directory, evidence storage limit, administrator creation, time zone, recording folder, camera discovery and indexing confirmation. Show how to open the local browser UI.
- Configure managed startup of the database, API, web UI and worker after reboot. Verify service health, offline startup with installed assets and recovery after a failed launch.
- On a clean supported machine, a second operator must install and run a search without terminal commands. Exercise upgrade, failed upgrade rollback, repair and uninstall. Preserve original recordings and keep application data by default. Verify the retained installation can be restored.


### Final distribution

- [ ] **F4 · Release.** Integrate the approved `projectV3` candidate into `main` through a reviewed PR. Verify CI and that the distributed build matches the approved main revision. Repeat affected checks if the merge changed the candidate. Publish and verify the annotated `v3.0.0` tag on that revision. Record approval, PR, hash, version, tag and artifact location. Deliver the installation, operator and recovery guides, supported sources and hardware, measured limits, known issues, release notes and evaluation report. Verify a second machine can reproduce the documented setup. Archive the final checklist and start a maintenance log.

## Resume on a different machine

From the repository root inspect the checkout before starting services.

```powershell
git status -sb
git branch -avv
git log -6 --oneline
git diff --stat
git diff --cached --stat
```

Fetch branches and tags when connected. On a clean checkout use `projectV2` through H5, check the recorded PR and remote refs during G1-G4, then switch to `projectV3` for M16 onward and compare the recorded revision using `git show --stat <revision>`. If the commit is missing, recover it from the handoff source before proceeding. Preserve local work. Never reset a dirty checkout to match this file.

- **Environment.** Record OS, CPU/GPU, free disk, Python and Node versions, dependency locks, service versions and configuration variable names. Recreate environments from the repository. Do not copy virtual environments or assume matching drive letters.
- **Data.** Restore an authorized disposable database copy or documented fixture. Verify migration version, site ID, time zone, archive mount, manifest checksum, model fingerprints, indexed window and available workers. Keep credentials, raw photos, videos, database dumps, trained weights and private logs out of Git.
- **Local reference.** The previous isolated preview used port 5178, API 8077, database `test_r11a_qa` at 0030 and Sequence 1 cameras 0–7 on 25 December 2026 (Asia/Kolkata). Confirm these locally. A localhost link on another machine requires its own running services. Never substitute the primary database for missing test data.
- **Smoke check.** In the configured environments run `python -m pytest tests/unit`, `npm --prefix web run build` and `git diff --check`. Verify playback and one indexed query against the intended isolated site before a browser run. Record skipped dependencies and any environmental differences.

## Progress log

Append one row per handoff. Include the exact reproduction command or link to a tracked report with commands, environment, expected and actual outcomes. Record a specific missing input for blocked checks.

| Date | Task / revision | Change and evidence | Remaining work or blocker | Resume action |
|---|---|---|---|---|
| 2026-12-29 | Planning at `ee53c1f` plus local R11g | Consolidated sequence and [existing R11g evidence](../../archive/project-history/reports/search_ordering_and_conversation_checks.md). Documentation update only. | R11g checkpoint and candidate acceptance pending | H0, then H1 |
| 2026-12-29 | `c077c9b` + `f7d855c` (`H0`) and uncommitted `R11h` (`H1`–`H3`) | Committed R11g (`c077c9b`) & docs (`f7d855c`). Created frozen matrix, replayed `165+20+32` Search cases, `12 OBS`, map revision switch, `24/24` D-01, 7-tab & integration/integrity suites in [R11h report](../../archive/project-history/reports/search_and_operator_regression_report.md). | Actual `200%` Chrome zoom pending manual verification (`/browser` blocked on `DevToolsActivePort`); `H4`–`H5` & push pending | Owner review, manual `200%` zoom, commit R11h, then `H4` (`R9h`) & `H5` (`R10k`) |
| 2026-12-29 | R11h review | Owner confirmed actual 200% browser zoom. H3 closed. | H2 reopened for search assertions and unresolved cases. | Owner checkpoint, then H2 corrections before H4/H5. |
| 2026-12-29 | `fcd2388` + uncommitted H2 closure | Strengthened harness (`11` negative tests), fixed accessory/bag-negation/word-camera/pairing/route/`CONV-008`/`CONV-019` defects, verified `162/1/2` standalone, `19/1` conv (`CONV-008` & `019` PASS), `32/32` unseen, `26/26` fresh, `12/12` post-fix D-01, Map-ON/unavailable lifecycle ([search_and_operator_regression_report.md](../../archive/project-history/reports/search_and_operator_regression_report.md)). | Uncommitted for owner review; `H4` (`R9h`), `H5` (`R10k`), `G1`–`G4`, `D1`–`D3`, `M16` pending | Owner review & commit, then `H4` (`R9h`) & `H5` (`R10k`) |
| 2026-12-29 | H2 owner checkpoint review | Reconciled 67 standalone retrievals and added accessory and photo instruction tests. | Browser replay and final checks in progress | Inspect closure logs under `artifacts/qa/r11h` before marking H2 complete. |
| 2026-12-29 | Final H2 pass above `fcd2388` | Watch disclosure, photo instructions, request-ID matching and [corrected totals](../../archive/project-history/reports/search_and_operator_regression_report.md). 67 unique retrievals, 4/4 additional photo conversations and 12/12 warm trials. | One concurrent paused-frame retest timed out and passed alone. Monitor resources during acceptance. | Owner review and commit, then H4 and H5 against that revision. |
| 2026-12-30 | `H4` (`R9h`) & `H5` (`R10k`) technical acceptance (`cac43ff` + `DEF-H4H5-01` fix) | Fixed `DEF-H4H5-01` (`app/api/on_demand.py` missing `require_site` import). Passed post-fix build (`1.52 s`), `333` unit + `16` DB integration tests, `186/186` perf (`1.97 s` text / `2.01 s` img / `3.01 s` comb warm med), `24/24` D-01, 8-cam `0.0 s` sync @ `120 s`, 14-step map rev A→B, 3-mode E2E + PNG/PDF, 22/25-cam sim (`0 px` overflow), `0029↔0030` & `123.2 s` rebuild (`48 s` + `20` hits), unchanged checksums. Recorded in [LOCAL_RELEASE_ACCEPTANCE.md](LOCAL_RELEASE_ACCEPTANCE.md). | Independent human operator trial (§23) and owner review checklist (§24) remain **PENDING** before `G1`–`G4`; changes uncommitted for owner review. | Run human trial on `http://127.0.0.1:5180`, sign off §24, commit, then start `G1`. |
| 2026-12-30 | Owner approval and pre-merge cleanup | Owner confirmed H4/H5 UI and operator testing and approved the candidate. Renamed active tooling and Docker containers, archived historical material, and passed post-cleanup regression checks. See [repository layout](../guides/REPOSITORY_LAYOUT.md). | Changes ready for owner commit. | Start G1 after owner commit. |
| 2026-12-30 | G3, G4 and I1 | Verified remote tag and branch in a clean clone. Exercised local installation with installed images and models, isolated 0029 to 0030 upgrade and CPU worker polling. See [installation evidence](../guides/local_installation.md). | Second-machine acceptance and recovery pending I3. | Review I1 and proceed to I2. |
| 2026-12-30 | I2 started, installers later moved to F3 | Packaged administrator setup and worker credentials. Edge verified first sign-in, logout, stale cookie rejection and re-login on a disposable installation. | Operator permissions and full audit checks pending. | Continue I2 before recovery testing. |
| 2026-12-30 | I2 camera grants and F3 sequencing | Edge on isolated SCOUT cameras 0 and 1 verified assigned playback (206), unassigned stream denial (403), blocked site and account APIs, and session revocation (401). Unit suite 348 passed, 3 optional skips. | Operator playback only. Installers deferred until after final review. | Extend authorized coverage and search, then check exports, temporary photos and audit records. |
| 2026-12-30 | D1 started alongside I2 | Added [external source inventory and corrected timing](../guides/scout_frames_to_video.md#d1-full-source-check). Eight local samples provide 9,600 of 263,120 timed images. Camera 0 sample passed the decoded timing audit. | Full source drive unavailable during local check. | Verify the full inventory, disk budget, conversion, checksums and independent backup before sign-off. |
| 2026-12-30 | I2 local access verification | Schema 0033. Assigned coverage, opt-in search, owner checks, permission revocation, photo isolation and admin access log. See [roles and verification](../guides/local_installation.md#search-and-access-checks-schema-0033). 382 unit tests passed, 3 optional skips. | Local trusted host only. Restricted accounts cannot access journeys or exports. Full-site and restore checks remain open. | I3 isolated backup and restore. |
| 2026-12-30 | I3 local recovery on feature/m16-installation | [Schema 0033 rehearsal](../guides/local_recovery.md#local-rehearsal) took 11.4 s for backup and 31.5 s for restore. 391 tests passed, 3 optional skips. | Small fixture only. Independent acceptance pending. | Repeat with a second operator and record the outcome. |
| 2026-12-30 | M16 operator review | Scheduled EDIT-059 through EDIT-069 across U1–U7, calibration, journey regression and F3. | Planning only. Independent I3 and full-site checks remain open. | Capture the original timings and reproduce EDIT-065 before U1 changes. |
| 2026-12-30 | Initial operator testing concluded | Consolidated earlier revisions, all 20 feature targets and the remaining implementation sequence at the top of this file. | Documentation only. Additional camera map feedback can be collected at U6. | Preserve the working tree and start the U1 baseline. |
| 2026-12-30 | U1 local verification | [18 mixed-mode trials, pause, offline recovery and Edge retry](../guides/search_during_indexing.md). 396 unit tests passed, 3 optional skips. | Two short clips on CPU. Eight-camera site unchanged. Repeat at scale in D3. | U2 folder selection and shared registration. |
| 2026-12-30 | U2 local verification | Windows and mounted paths matched. Eight clips registered once. Edge desktop, narrow layout and mixed selection checks passed. 410 unit tests passed, 3 optional skips. | Short clips, isolated services. Full indexing timing remains open. | U3 connection and readiness. |
| 2026-12-30 | U3 local comparison | [Eight full recordings](../guides/connection_readiness.md) connected in 375 s versus 643 s. Edge confirmed real pause, resume and a scoped text search during indexing. 412 unit tests passed, 3 optional skips. | First prepared interval took 918 s versus 722 s under different loads. Full indexing pending. | Verify remaining U3 gates and proceed to U4. |
| 2027-01-01 | U4 local review | [Desktop and mobile checks](../guides/search_review.md) covered date correction, camera changes and full, partial and zero coverage. A desktop search returned matches on retry. | U3 ended at 30/32 and 21/32. Check cold-start latency and independent usability. | U5 ranking and filtering. |
| 2027-01-01 | U5 local ranking | [Edge and unit checks](../guides/sighting_review.md) verified three search modes, saved order, filtering and decisions beyond 30. | Manual cutoff only until labelled validation at A5. | U6 rapid review and printing. |
| 2027-01-01 | U6 local review | [Grid and paired exports](../guides/journey_review.md) passed in Edge. Saved map revision survived a subsequent edit. | Cold worker timeout recovered on retry. No independent acceptance yet. | U7 operator walkthrough. |
| 2027-01-01 | U7 browser baseline | Six photo and combined searches completed. The [remediation plan](OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md) tracks all 12 findings. | Assisted setup, manual checks and independent acceptance remain open. | U7a draft and decision regression tests. |
| 2027-01-01 | U7a local checks | Draft restoration, both Undo paths, PDF and reopen passed. | U7f human verification remains open. | U7b search interpretation. |
| 2027-01-01 | U7b local checks | Prediction and order guards, clarification, date suggestions and follow-up scope passed. | P41 transient disable did not recur. Keep the U7e state checks. | U7c photo selection. |
| 2027-01-01 | U7c local checks | Explicit preview, crop cancellation, expiry, photo and combined search replay passed in Edge. | U7f human verification remains open. | U7d registration and recording dates. |
| 2027-01-01 | U7d local checks | Future dates blocked before writes. Eight shared starts, one-file retry and previous attempts verified. | U7f human verification remains open. | U7e feedback and responsive layout. |
| 2027-01-01 | U7e local checks | Worker and storage labels, review blockers and 390 px playback timing and recovery checked in Edge. | Original P41 trigger unconfirmed. | U7f regression and human acceptance. |
| 2027-01-01 | U7f in progress | Fixed stale paused-frame capture. Replayed 46 prompts, six photo searches, journey exports and recovery. | One extra concurrent search timed out. Human acceptance, native printing and browser zoom remain open. | Follow the [U7f retest record](OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md#u7f-retest-record). |
| 2027-01-01 | U7f independent trial prepared | Fresh accept-fixed installation on localhost port 5234. Verified setup mode, empty accounts and sites, eight clips and text worker readiness. | No independent outcome yet. | Record the [uncoached retest](../guides/operator_acceptance.md#independent-retest-on-accept-fixed) separately from the assisted trial. |
| 2027-01-01 | D1 metadata only | [Timestamp precheck](../guides/scout_frames_to_video.md#local-timestamp-precheck--1-january-2027) covered all 22 cameras and 11,960 frame numbers. | Sequence 2 media drive unavailable. No local volume has the estimated 29 GB output space. | Check actual sources, output capacity, frame maps and backup when mounted. |
| 2027-01-02 | D1 partial, D2 pilot measured | [21 converted videos staged and 21 rehearsal clips registered](../guides/scout_rehearsal_benchmark.md). Cameras 0 and 2 indexed in 276.19 s. Remaining clips enabled. | Camera 24 missing. Two false white-shirt matches. Full coverage and independent evaluation pending. | Verify completion and repeat retrieval without touching the reserved interval. |
| 2027-01-02 | Day 3 candidate (`projectV3` uncommitted) | Cut cold 21-cam search median `15.000 s -> 2.703 s` (`EDIT-082`: single legacy crop read, 16-worker 32-deep filter, worker `TEXT_VECTORS` cache; `12 s cam_0` fresh hint overhead `1,645 B`). Verified 21-cam paused search, overlap preview, lock, `120/1685` sighting review, paired `Map Off -> Map On` (`travel_prior`), 3-page PDF, `536` unit + `5` Node tests + `tsc` in [benchmark](../guides/scout_rehearsal_benchmark.md#day-3-candidate--workflow-verification--2-january-2027). | `EDIT-083` absent/wider-window garment checks, Day 4 stress replay, `U7f` human trial, real zoom, native print, `I3`, Cam 24 / `D1–D3` open. | Day 4 replay & `U7f` human trial before candidate freeze. |
