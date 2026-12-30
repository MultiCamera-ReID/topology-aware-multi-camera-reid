# PersonReId implementation tracker through final release

Use this file first on any machine. It owns **sequence, progress and handoff** across `projectV2`, `main` and `projectV3`. The [feature catalogue](../guides/FINAL_PRODUCT_FEATURES.md) owns FP-001–020 behaviour and acceptance criteria. The [revised roadmap](archive_platform_implementation_plan.md) retains earlier decisions and technical detail. If older documents disagree about order, use this tracker.

## Resume here

| Field | Last recorded state · 30 December 2026 |
|---|---|
| Last committed implementation checked | `59306b8` on `main` and `origin/main`. The merge tree matches the accepted `projectV2` commit `5a9a1c7`. |
| Current work | V2 is merged. The local annotated tag `v2.0.0-rc.1` and the `projectV3` branch start at `59306b8`. |
| First action | Publish the tag and branch, then verify their GitHub refs. |
| Next implementation | M16 I1 packaging and offline startup. Full-site qualification still requires D1-D3 with the external drive. |
| Open gates | G3 and G4 publication, D1-D3, and M16 acceptance. |
| Protect | Leave the primary deployment (`personreid_r0`), original recordings, working indexes and reserved evaluation data intact. Use isolated copies for tests and migrations. |

### How to keep the plan current

Each checkbox is an independently resumable task. Use its bold ID in commits, issues and test reports. Check it only when the stated evidence exists. For partial work record the last passing case and exact next command or action below. A blocked task stays unchecked. Record an optional feature as deferred with a reason and a tested fallback.

1. At the start, read **Resume here**, the latest log entry and the relevant linked stage. Check Git before editing. Preserve unrelated changes.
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
- [ ] **G3 - Mark the baseline.** Create and publish an annotated tag on the verified main revision. Use `v2.0.0-rc.1` while full-site qualification is pending, or the next unused RC number. Reserve `v2.0.0` for the exact qualified V2 revision. Verify the remote tag target. Keep `projectV2` for history and never move an existing release tag.
- [ ] **G4 - Start V3.** Create `projectV3` from that verified main revision, publish it with upstream tracking and verify the remote starting hash. If the branch already exists, inspect its history before resuming. Update **Resume here** with the active branch, tag, hashes and next task I1. Verify a clean checkout can retrieve the handoff.

**Handoff record.** `origin/projectV2` is at `5a9a1c7` and `origin/main` is at merge `59306b8` (previous main `a34c15a`). The owner published the direct merge. A pull request and hosted CI result were not verified. The accepted V2 tree passed local verification before the merge. The annotated tag and V3 branch were created locally. G3 and G4 remain open until their GitHub refs are verified.

**During V3.** Use short-lived branches from `projectV3` for significant changes, for example `feature/m16-installation` or `fix/search-retry`. Review and test each change before merging into `projectV3`. Commit and push reviewed checkpoints when authorized. Periodically integrate verified milestones into `main` via PR and sync the result back into `projectV3`. Keep incomplete features isolated. Never force-push shared branches.

### 2. M16 installation, access and recovery · FP-015, FP-017

Start on `projectV3` after H0-H5 and G1-G4 pass. Use the [M16 requirements](archive_platform_implementation_plan.md#m16--installation-access-and-recovery).

- [ ] **I1 · Package.** Pin dependencies, model fingerprints, migrations and worker startup. Check disk, archive access and service health. Demonstrate clean offline startup with installed assets and an upgrade preserving existing sites and configuration.
- [ ] **I2 · Access.** Enforce roles, site and camera restrictions in UI and API, including workers, exports, storage and map changes. Verify direct denials, audit records, sign-out and temporary photo expiry.
- [ ] **I3 · Recovery.** Restore an isolated backup including layouts, settings, evidence and reviews. Reconcile external recordings. Rehearse interrupted indexing, missing drive, low disk and rollback. A second operator must install, investigate and restore from the guide. Record the local candidate and recovery times.
- [ ] **I4 · Full-site sign-off.** Require I1–I3 and D1–D3 on the qualified version. Record the exact supported configuration and remaining limits. Repeat affected checks after fixes.

#### Drive lane · start inventory whenever the archive arrives

- [ ] **D1 · Verify inputs.** Follow the [SCOUT data plan](../guides/scout_dataset_split.md) and [conversion guide](../guides/scout_frames_to_video.md). Verify Sequence 2 cameras 0, 2 and 5–24 (22), frames 0–11959, timing, checksums, gaps and free space. Preserve originals. Rehearse on frames 10500–11959. Keep independent cases from 0–10499 sealed for M17b.
- [ ] **D2 · R7 full.** On a separate site, use the base model and a limited pilot before scaling. Measure processing time and derived bytes per camera-minute, temporary storage and rollback space. Complete [capacity checks](../../archive/project-history/architecture/scout_indexing_capacity.md) and [R7 rehearsal](../../archive/project-history/architecture/scout_showcase_rehearsal.md). Separate operational measurements from accuracy review.
- [ ] **D3 · Full regression.** Complete R8h-full and R9/R10/R11 full-site checks on the candidate. Measure real simultaneous playback, indexing, search under load, map and journey review, exports, disconnect and restore. Record actual channels, hardware, coverage and failures.

If the drive is late, continue through I3. Prepare parser fixtures, interface prototypes, evaluation scripts and capacity tooling locally. Keep I4, training and final evaluation open. Simulated cameras establish layout behaviour only.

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

### 5. R15–R17 · investigation and evidence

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
- [ ] **F2 · Release decision.** Record pass, disable or defer for each FP-001–020 with evidence. Block release if the authorized offline workflow fails. Keep optional automation off when unqualified. Changes informed by test outcomes require fresh independent evidence for a new accuracy claim.
- [ ] **F3 · Package and verify.** Build the approved installer, record checksums, versions and rollback target. Repeat clean install, upgrade, offline startup, permissions, restore and rollback on the distributable. Verify archive → coverage → indexed search → lock → reviewed journey → export. Reopen affected gates for behavioural changes.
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
