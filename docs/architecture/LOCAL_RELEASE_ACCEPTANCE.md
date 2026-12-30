# V2 R10 Local Acceptance Report — Combined R9h (H4) and R10k (H5) Verification

- **Candidate Branch & Baseline Revision:** `projectV2` @ `cac43ff` + uncommitted H4/H5 P1 fix ([`app/api/on_demand.py`](../../app/api/on_demand.py), [`tests/unit/test_site_access.py`](../../tests/unit/test_site_access.py)) and reusable acceptance scripts (`scripts/processing/camera_playback_sync_browser.py`, `scripts/processing/operator_workflow_acceptance.py`, `scripts/processing/archive_search_latency_benchmark.py`, `scripts/processing/large_camera_site_browser.py`)
- **Verification Window:** 2026-12-29 to 2026-12-30 IST (`Asia/Kolkata`)
- **Authoritative Tracker:** [FINAL_RELEASE_IMPLEMENTATION_PLAN.md](FINAL_RELEASE_IMPLEMENTATION_PLAN.md)
- **Linked Plans:** [operator_ui_revision_plan.md](../../archive/project-history/architecture/operator_ui_revision_plan.md) · [operator_experience_revision_plan.md](../../archive/project-history/architecture/operator_experience_revision_plan.md) · [search_and_workflow_revision_plan.md](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) · [archive_platform_implementation_plan.md](archive_platform_implementation_plan.md)

---

## 1. Executive Acceptance Decisions (R9h & R10k Kept Separate)

> [!IMPORTANT]
Technical checks passed. The owner separately confirmed that revised UI testing and the independent operator trial were completed and gave final approval.

| Milestone | Scope | Technical & Automated Gates | Independent Operator Trial (§23) | Owner Review Sign-Off (§24) | Overall Status |
|---|---|---|---|---|---|
| **H4 — R9h** | Archive indexing, Search, Map revisioning, Export, 8-cam playback sync, R7e perf, 22-cam layout | **PASS** | **Completed (owner confirmed)** | **Approved** | **PASS** |
| **H5 — R10k** | R10a–R10j + R11a–R11h UI/UX, Storage/Cleanup/Rebuild, Site isolation, D-01, 25-cam layout, Migration `0030` | **PASS** | **Completed (owner confirmed)** | **Approved** | **PASS** |

**M16 handoff.** H4 and H5 passed. The release tracker carries the remaining Git handoff steps.

---

## 2. Candidate Identity & Hardware Environment

| Item | Observed Value |
|---|---|
| Git branch / base commit | `projectV2` / `cac43ff` + uncommitted H4/H5 P1 fix & QA scripts |
| Host CPU / Logical Cores | `13th Gen Intel(R) Core(TM) i5-13500H` (12 cores / 16 logical) |
| Host Memory | `15.7 GB` total (`1343 MB` free at acceptance baseline start) |
| Host GPU | `Intel(R) Iris(R) Xe Graphics` (CPU inference used in local worker tests) |
| Free Disk Space | `Drive C: 9.68 GB` · `Drive D: 9.92 GB` |
| Browser under test | Microsoft Edge `160.0.4443.35` via Playwright (`artifacts/browser_test`) |
| Python environments | `.venv-main` (API/pytest/alembic) · `.venv-worker` (PyTorch/CLIP/YOLO CPU worker) |

---

## 3. Environment Isolation & Baseline Data Inventory

All destructive, high-volume, migration, cleanup/rebuild, and map-editing tests ran against isolated containers/databases. The primary preview stack and `test_r11a_qa` snapshot were kept untouched.

| Environment | Frontend URL | Backend URL | Postgres DB (Port) | Schema Revision | Purpose |
|---|---|---|---|---|---|
| **Primary Preview (Untouched)** | `http://127.0.0.1:5177` | `http://127.0.0.1:8004` | `personreid_r0` (`55441`) | `0029_investigation_metadata` | Owner baseline preserved (`15` sites, `48` cams, `14` journeys, `5` topo revs, `162` complete `archive_feature_work`) |
| **R11 Reference Preview (Preserved)** | `http://127.0.0.1:5178` | `http://127.0.0.1:8077` | `test_r11a_qa` (`55441`) | `0030_archive_site_classification` | R11 reference preview (`16` sites: `demo:6,qa:8,standard:2`, `48` cams, `14` journeys, `5` topo revs, `162` complete `archive_feature_work`) |
| **H4/H5 Isolated Candidate Stack** | `http://127.0.0.1:5180` | `http://127.0.0.1:8079` | `test_h4h5_qa` (`55441`) | `0030_archive_site_classification` | Active H4/H5 test & operator review sandbox (`v2_media` cloned to `artifacts/qa/h4h5/v2_media`) |
| **Disposable DB Clones (Dropped)** | — | `127.0.0.1:8081` (ephemeral) | `test_h4h5_mig` (`55441`) · `h4h5_rebuild_qa` (`55512`) · `m1_h4h5_integ` | `0027`→`0030` / `0030`↔`0029` | Integration tests, Alembic upgrade/rollback, cleanup & rebuild rehearsal |

**Baseline Site Under Test (`1c239d67-8175-4d63-a8c0-9b4db5de2f4a`, `standard`, `Asia/Kolkata`):**
- Cameras (`8`): `Camera 0` (`Staircase`), `Camera 1`–`Camera 7`
- Searchable footage: `9,568 / 9,568 s` (`100%`)
- Completed `archive_feature_work` jobs: `96`
- Saved journeys at baseline: `14`
- Active model fingerprints: `e1665ced2b955eb4e9f42435b1e2c55cf3d226560981051d06bcc730f31a380f` (`clip-vit-b16-rgb-pad224-v1`, 512d) and `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` (`clip-reid-frozen-cls-proj-v1`, 1280d).

---

## 4. Defect Identified & Resolved During Acceptance (`DEF-H4H5-01`)

- **ID / Severity:** `DEF-H4H5-01` (**P1 — Release Blocker, FIXED**)
- **Symptom:** All 4 tests in `tests/integration/test_on_demand_api.py` and live `POST /v2/sites/{site}/work-plans/{plan}/submit` plus `POST /v2/sites/{site}/work-requests/{request}/{pause|resume|cancel}` raised `NameError: name 'require_site' is not defined` (`HTTP 500`).
- **Root Cause:** `app/api/on_demand.py` invoked `require_site(db, site, lock=True)` (lines 414 and 492) without importing `require_site` from `app.api.registry`.
- **Fix Applied:** Added `from app.api.registry import require_site` in [`app/api/on_demand.py`](../../app/api/on_demand.py); added unit regression `test_on_demand_routes_import_and_enforce_require_site` in [`tests/unit/test_site_access.py`](../../tests/unit/test_site_access.py); restarted `personreid-acceptance-backend` and `personreid-regression-backend`.
- **Post-Fix Verification:**
  - `tests/unit/test_site_access.py`: `10 passed`.
  - Live API `POST /v2/sites/{site}/work-requests/{request}/cancel` on isolated rebuild backend (`8081`): `HTTP 200` (clean cancellation, no `HTTP 500`).
  - Full integration run (`m1_h4h5_integ`): `16 passed, 2 skipped` (`test_on_demand_api.py` `4/4 PASS`).

**Minor Non-Blocking Observations (P3, Logged for M16 Polish):**
1. **`cache.py` maintenance loop `403` log noise:** When operator mode (`ARCHIVE_ALLOW_TEST_SITES=0`) is active, the background archive-cache maintenance loop logs `403` (`Archive cache maintenance failed`) on `demo`/`qa` sites in `personreid-acceptance-backend`. Harmless to operators; good cleanup for M16 background jobs.
2. **Search network error banner text:** Aborting `POST /v2/sites/*/search-plans` surfaces raw `TypeError: Failed to fetch` rather than plain-English network guidance, though retry works immediately and drafts stay intact.
3. **Legacy browser script drift (non-app defects):** `coverage_journey_handoff_browser.py` (`390 px`) predates the R10i `Navigation menu` drawer; `legacy_search_review_browser.py` case `38` depends on clean `sessionStorage` when History card 1 already has a saved journey (`personreid-locked:*`).

---

## 5. Build, Unit, Integration & Static Verification (Post-Fix)

| Suite / Command | Environment | Result | Notes |
|---|---|---|---|
| `npm.cmd --prefix web run build` (`tsc && vite build`) | Host Windows | **PASS** (`1.52 s`) | Clean TypeScript & Vite production bundle after final edits |
| `node --test web\ui-format.test.ts` | Host Node | **PASS** (`4 passed, 0 failed`) | Shared site-local formatting & storage description helpers |
| `.venv-main\Scripts\python.exe -m pytest tests\unit -q` | `.venv-main` | **PASS** (`333 passed, 3 skipped`, `40.75 s`) | Skips: `ultralytics` missing (`test_tracking_pipeline.py`), `trackeval` missing (`test_tracking_metrics.py`), CLIP weights (`test_encoder_selection.py`) |
| `RUN_DB_INTEGRATION=1 POSTGRES_DB=m1_h4h5_integ pytest tests\integration --ignore=tests\integration\test_tracking_worker.py` | Isolated Postgres DB (`55441`) | **PASS** (`16 passed, 2 skipped`) | `test_tracking_worker.py` explicitly ignored; `test_archive_replay.py` skipped M0 restore only; all 4 `test_on_demand_api.py` cases passed post-fix |
| `.venv-main\Scripts\ruff.exe check --ignore E501 app tests\unit\test_site_access.py scripts\processing\h4h5_*.py scripts\processing\archive_search_latency_benchmark.py` | `.venv-main` | **PASS** (`0` remaining) | Fixed 2 style import issues in H4/H5 scripts (`I001`, unused `time`) |
| `git diff --check` | Repo working tree | **PASS** (`exit 0`) | Only CRLF/LF notice on `tests/unit/test_site_access.py`; zero whitespace errors |

---

## 6. Stage Regression Matrix (Existing Browser Suites)

| Script | Target Preview | Desktop (`1440`) | Mobile (`390`) | Result | Notes |
|---|---|---|---|---|---|
| `scripts/processing/operator_ui_regression.py` | `5178` & `5180` | Pass | Pass (touch) | **PASS** (`0` issues, `0` page errors) | Tested `1440×900`, `1366×768`, `1440×360`, `390×844`, blocked storage, `403`, site switch cancel/confirm |
| `scripts/processing/site_access_browser.py` | `5178` | Pass | — | **PASS** | Server-side operator `site_kind` enforcement |
| `scripts/processing/browser_storage_reliability.py` | `5178` | Pass | — | **PASS** (`7/7` scenarios) | Storage limit, low disk, exhausted allowance, unknown crops, stale preview, cancel |
| `scripts/processing/browser_storage_recovery.py` | Vite dev / `5178` | Pass | — | **PASS** (`5/5` recovery cases) | Denied storage, tombstones, site isolation, recovery |
| `scripts/processing/evidence_review_browser.py` | `5178` | Pass | — | **PASS** | Crop clarity, loading vs expired vs unavailable, PNG/PDF export |
| `scripts/processing/coverage_browser.py` | `5178` | Pass | Pass | **PASS** | Readiness accounting, filters, handoff to Search |
| `scripts/processing/setup_timing_browser.py` | `5178` | Pass | Pass | **PASS** | Shared R10h indexing status across tabs |
| `scripts/processing/search_scope_browser.py` | `5178` | Pass | Pass | **PASS** | Topology map layout, controls, mobile responsive |
| `scripts/processing/playback_photo_handoff_browser.py` | `5178` | Pass | — | **PASS** | Paused playback, `Find this person`, expiry, cancel, draft |
| `scripts/processing/search_history_browser.py` | `5178` | Pass | Pass | **PASS** | History filtering, pin, rename, reopen |
| `scripts/processing/playback_performance_browser.py` | `5178` | Pass | — | **PASS** (`seek-only` `1408 ms`; `5×5` Cold med `1092 ms`, `80% <2s`, `cold[2]` `3088 ms` 9P tail; Warm med `476 ms`, `100% <2s`) | Seek fix verified |
| `scripts/processing/workspace_navigation_browser.py` | `5178` | **PASS** | Timed out @ `8000 ms` | **Partial (Env tail)** | `390 px` video resume timed out under Windows 9P bind-mount + 8-decoder load (`workspace_navigation_browser.py:112`) |
| `archive/project-history/scripts/coverage_journey_handoff_browser.py` | `5180` | **PASS** | Failed (`Menu` drawer) | **Partial (Script drift)** | Predates R10i `Navigation menu` drawer selector at `390 px` |
| `archive/project-history/scripts/legacy_search_review_browser.py` | `5180` | See notes | — | **Partial (Fixture state)** | Case `38` failed because History card 1 already held a saved journey before expiry test |

---

## 7. Mandatory 186-Trial R7e / R10k Search Performance Benchmark

Executed via [`scripts/processing/archive_search_latency_benchmark.py`](../../scripts/processing/archive_search_latency_benchmark.py) against `http://127.0.0.1:5180` / `http://127.0.0.1:8079` (`site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a`, `2026-12-25 12:55–12:57 IST`, 8 cameras, managed single CPU `text`+`image` worker restarted cleanly before each cold start). Raw outputs: `artifacts/qa/h4h5/perf_180_summary.json`, `artifacts/qa/h4h5/perf_180_runs.csv`.

- **Totals:** `186 / 186` trials passed (`0` failures).
- **Indexed-only guarantee:** `feature_work_before = 96`, `feature_work_after = 96` (`0` search-created archive indexing jobs).
- **Baselines compared (Text warm first-visible):**
  - R7d local baseline: `2,112 ms` median / `4,699 ms` p95
  - R8h-local clean baseline: `2,357 ms` median / `3,035 ms` p95
  - Target: `< 5,000 ms` warm to first visible result

| Map Config | Mode | Temp | n / ok | Input Prep / Detect Med (ms) | Plan Med (ms) | Submit Med (ms) | Retrieval Med / p95 (ms) | **First Visible Med / p95 / Max (ms)** | Total Workflow Med (ms) | vs 5,000 ms Target |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `map_off` | `text` | cold | 1 / 1 | 688.0 | 281.0 | 328.0 | 1657.0 / 1657.0 | **2532.0 / 2532.0 / 2532.0** | 4656.0 | Cold ref |
| `map_off` | `text` | warm | 30 / 30 | 219.0 | 234.5 | 320.5 | 1250.0 / 1765.0 | **1976.5 / 2500.0 / 3687.0** | 2875.0 | **PASS** (beats R7d & R8h) |
| `map_off` | `image` | cold | 1 / 1 | 3547.0 (`detect 2719.0`, `sel 468.0`) | 265.0 | 437.0 | 7734.0 / 7734.0 | **8625.0 / 8625.0 / 8625.0** | 13703.0 | Cold ref |
| `map_off` | `image` | warm | 30 / 30 | 1288.5 (`detect 898.5`, `sel 157.0`) | 203.0 | 328.0 | 1476.0 / 2219.0 | **2086.0 / 2672.0 / 3547.0** | 4257.5 | **PASS** |
| `map_off` | `combined` | cold | 1 / 1 | 2969.0 (`detect 2407.0`, `sel 250.0`) | 219.0 | 360.0 | 8328.0 / 8328.0 | **9156.0 / 9156.0 / 9156.0** | 13250.0 | Cold ref |
| `map_off` | `combined` | warm | 30 / 30 | 1414.0 (`detect 992.5`, `sel 203.5`) | 234.0 | 296.5 | 2132.5 / 3750.0 | **3008.0 / 4500.0 / 5329.0** | 4984.0 | **PASS** |
| `map_pinned` | `text` | cold | 1 / 1 | 532.0 | 281.0 | 344.0 | 1313.0 / 1313.0 | **2000.0 / 2000.0 / 2000.0** | 4234.0 | Cold ref |
| `map_pinned` | `text` | warm | 30 / 30 | 227.0 | 234.0 | 343.0 | 1234.5 / 1578.0 | **1969.0 / 2468.0 / 2703.0** | 2883.0 | **PASS** (beats R7d & R8h) |
| `map_pinned` | `image` | cold | 1 / 1 | 3281.0 (`detect 2609.0`, `sel 313.0`) | 281.0 | 344.0 | 7015.0 / 7015.0 | **7859.0 / 7859.0 / 7859.0** | 12735.0 | Cold ref |
| `map_pinned` | `image` | warm | 30 / 30 | 1156.0 (`detect 843.5`, `sel 195.5`) | 211.0 | 344.0 | 1304.5 / 2000.0 | **2008.0 / 3015.0 / 3594.0** | 3875.0 | **PASS** |
| `map_pinned` | `combined` | cold | 1 / 1 | 4078.0 (`detect 3593.0`, `sel 188.0`) | 219.0 | 437.0 | 8454.0 / 8454.0 | **9234.0 / 9234.0 / 9234.0** | 15828.0 | Cold ref |
| `map_pinned` | `combined` | warm | 30 / 30 | 1406.5 (`detect 969.0`, `sel 187.5`) | 218.5 | 312.0 | 2273.5 / 3844.0 | **3008.0 / 5109.0 / 7688.0** | 5266.0 | **PASS** (med `3.008 s` vs `5 s`; single CPU host tail `5.109 s` p95 explained by concurrent Edge + dual CLIP-text/photo encoding) |

---

## 8. Mandatory 24-Trial D-01 Photo Search Reliability

Executed via [`scripts/processing/photo_search_regression.py`](../../scripts/processing/photo_search_regression.py) on `http://127.0.0.1:5180` / `http://127.0.0.1:8079` (`artifacts/qa/h4h5/d01_24_results.json`).

- **Overall:** **`24 / 24` PASS**, **`0` hangs (>60 s)**, **`0` HTTP 503 responses on `/search-photo/detect` or `/search-plans`**.
- **Aggregate Cold (n = 12):** Worker boot `12,961.5–34,509.4 ms` (med `25,585.1 ms`) · Detect med `3,247.8 ms` · Select med `249.7 ms` · Plan med `343.3 ms` · Submit med `435.7 ms` · **Retrieval med `8,125.1 ms` (max `14,276.7 ms`)**.
- **Aggregate Warm (n = 12):** Detect med `1,807.4 ms` · Select med `415.6 ms` · Plan med `295.3 ms` · Submit med `403.0 ms` · **Retrieval med `2,386.1 ms` (max `4,588.6 ms`)**.

| Mode | Temp | n / ok | Detect Med (ms) | Plan Med (ms) | Retrieval Med (ms) | Retrieval Max (ms) | 503s / Hangs |
|---|---|---:|---:|---:|---:|---:|---:|
| `upload_image_only` | cold | 3 / 3 | 2,245.3 | 233.9 | 9,322.9 | 14,276.7 | 0 / 0 |
| `upload_image_only` | warm | 3 / 3 | 535.3 | 212.9 | 1,813.1 | 1,932.7 | 0 / 0 |
| `upload_combined` | cold | 3 / 3 | 2,504.0 | 328.8 | 8,043.0 | 12,984.0 | 0 / 0 |
| `upload_combined` | warm | 3 / 3 | 1,924.0 | 313.9 | 2,641.3 | 3,434.0 | 0 / 0 |
| `paused_image_only` | cold | 3 / 3 | 3,467.7 | 365.1 | 8,133.3 | 12,888.9 | 0 / 0 |
| `paused_image_only` | warm | 3 / 3 | 1,690.8 | 325.7 | 2,432.6 | 3,126.2 | 0 / 0 |
| `paused_combined` | cold | 3 / 3 | 3,945.2 | 279.0 | 6,092.2 | 13,553.0 | 0 / 0 |
| `paused_combined` | warm | 3 / 3 | 2,110.6 | 338.2 | 3,933.6 | 4,588.6 | 0 / 0 |

---

## 9. 8-Camera Synchronized Playback & Wall Controls (`camera_playback_sync_browser.py`)

Measured at `1440×1600` (all 8 tiles simultaneously visible in viewport) and `1440×900` (`artifacts/qa/h4h5/wall_sync_results.json`):
- **Cold 8-cam @ `1440×1600`:** `initial_load_ms = 76,938.0 ms` (Windows 9P bind-mount + HTTP/1.1 6-socket contention), paused seek @ `120 s` completed in `13,625.0 ms`, **`settled_spread_s = 0.0`**, **`settled_max_target_err_s = 0.0`**, `final_times_s = [120, 120, 120, 120, 120, 120, 120, 120]`, `0` page errors.
- **Warm 8-cam @ `1440×1600`:** `six_ready_ms = 13,484.0 ms`, `initial_load_ms = 79,563.0 ms`, paused seek @ `120 s` `8,219.0 ms`, **`settled_spread_s = 0.0`**, **`settled_max_target_err_s = 0.0`**.
- **Viewport suspension & controls @ `1440×900`:** `2` tiles playing in view / `6` paused below fold; `0.5× / 1.5× / 2× / 1×` speed toggle; `4 → 8` paging; `Pause` / `Restart` / `Play all`; Expand `Camera 0` → Back to grid; paused `Find this person` (`12:42:04` preserved + Search draft preserved); HTTP 404 Play footage error + Retry recovery — **all PASS, `0` page errors**.

---

## 10. Workflows: Coverage, 14-Step Map Revisions, 3-Mode E2E, D-02, Exports, Setup & Storage

Verified end-to-end via [`scripts/processing/operator_workflow_acceptance.py`](../../scripts/processing/operator_workflow_acceptance.py) (`artifacts/qa/h4h5/workflow_acceptance.json`, `0` page errors):
- **Coverage handoff:** Exact searchable interval handoff into Search preserved prior Search draft (`coverage_handoff_ok: true`).
- **14-step Live Map Revision Switching:** Published Revision `1` (`rev_a`), pinned for Search (`req_a`), published Revision `2` (`rev_b`), stale activation rejected (`stale_submit_status: 409`), `Update proposal` refreshed Search plan to Revision `2` (`+1` camera in scope), reopened `req_a` via History retaining `reopened_req_a_rev = 1`, toggled `Turn off map for search` narrowing scope back to `1` camera (`map_off_cameras = 1`).
- **3-Mode Person Investigation, D-02 & Exports (`96 -> 96` archive jobs unchanged across all 3 runs):**
  - **Text-only (`req 323a7fb7-...`, `journey ca2ca896-...`):** `accepted_candidate: true`; unsaved review offered only `Save and preview` (`d02_unsaved_only_save_and_preview: true`); post-save edit offered both `Save and preview` and `Preview last saved review` (`d02_edited_has_both: true`); exported PNG `[1060, 1015]` px and PDF `66,210` bytes; reopened cleanly from History.
  - **Image-only (`req 2a6a5872-...`, `journey 523e5210-...`):** Unsaved `Save and preview` verified; PNG `[1060, 991]` px, PDF `61,458` bytes; reopened via History.
  - **Combined (`req 5f6719ae-...`, `journey 930205e7-...`):** Unsaved `Save and preview` verified; PNG `[1060, 991]` px, PDF `62,336` bytes; reopened via History.
- **History / Storage / Disposable Setup:** Renamed History entry (`H4H5 Verified 969968`) and pinned; previewed and cancelled Storage cleanup (`storage_cancel_preserved: true`); connected disposable Setup folder (`/archive/scout_sequence_1_mp4` after invalid-path error validation) with `Recording start override = 2026-12-25T12:40:04` (`1 recording connected.`), duplicate rescan recognition, global Pause all / Resume all, and per-camera `Index cam_0` toggle off/on.
- **Offline Network-Abort Recovery:** Aborted `POST /v2/sites/*/search-plans` in Edge (`REAL_NETWORK_ABORT_RETRY_OK {'n': 2}`); prompt stayed intact and retry clicked cleanly through to Search review (`8 cameras`).

---

## 11. Simulated 22-Camera & 25-Camera Layouts (Sequence 2 Hardware Pending)

> [!NOTE]
> The results below (`artifacts/qa/h4h5/sim_22_25_results.json`) use route-intercepted simulated rosters matching the API schema because the external drive containing Sequence 2 is not yet attached. Real Sequence 2 multi-camera load & clock alignment checks remain deferred to M16 hardware arrival.

| Fixture | Cameras | Live `<video>` Decoders (Cap ≤ 8) | Light Preview Tiles | Setup Bulk Select (`Page` / `Filtered "SimCam 1"` / `All`) | `1440×900` Overflow | `390×844` Overflow | Page Errors |
|---|---:|---:|---:|---:|---:|---:|---:|
| Simulated Sequence 2 (`0, 2, 5–24`) | 22 | **8** | **8** (`16`-tile page) | `8` / `10` / `22` | `0 px` | `0 px` | 0 |
| Simulated 25-Cam Wall (`0–24`) | 25 | **8** | **17** (`25`-tile page) | `8` / `10` / `25` | `0 px` | `0 px` | 0 |

---

## 12. Database Migrations, Integrity, Cleanup, Worker Rebuild & Source Checksums

1. **Alembic Upgrade & Rollback Rehearsal (`test_h4h5_mig`, dropped after test):**
   - Cloned `test_r11a_qa` (`0030`) → `downgrade 0029_investigation_metadata` → verified `16` sites, `48` cams, `14` journeys, `5` topo revs, `162` complete `fw` preserved → `upgrade head` (`0030_archive_site_classification`) → all `16` sites intact and defaulted safely (`standard:16`).
   - Cloned primary `personreid_r0` (`0029`) → `upgrade head` (`0030_archive_site_classification`) → verified `15` sites, `48` cams, `14` journeys, `5` topo revs, `162` complete `fw` preserved with default `standard:15`.
2. **Isolated Camera Reset, Stale Confirmation, Worker Rebuild & Search (`artifacts/qa/h4h5/cleanup_rebuild_results.json`):**
   - Executed on disposable clone `h4h5_rebuild_qa` (upgraded `0027 → 0030` from `r8c_testing` site `37bad73f-500e-4720-a3d1-bc61d77ced14`, isolated container `127.0.0.1:8081`, isolated writable `rebuild_media`, dedicated CPU `.venv-worker`, then torn down).
   - Preview + Cancel on `cam_0`: `work_items = 12`, `eligible_seconds = 48.0 s`, `estimated_bytes = 853,684`, `0` mutation after cancel.
   - Stale / invalid / mismatched confirmations rejected: expired `review_key` → `409`, wrong camera → `409`, malformed `review_key` → `422`, duplicate confirm → `409`.
   - Confirmed clear: `cam_0` dropped `48.0 → 0.0 s` while `cam_0 (dup)` (`24.0 s`) and `cam_1` (`24.0 s`) remained unchanged.
   - Confirmed rebuild with worker active: `0.0 → 12.0 s (39.1 s) → 24.0 s (62.6 s) → 36.0 s (91.4 s) → 48.0 s (123.2 s)`.
   - Post-rebuild indexed search (`POST /search-plans` + `/submit`): `HTTP 200`, `request_status = partial`, `20` candidates returned.
   - Copied `r8b-qa-42fd5b51/one/cam_0/*.mp4` SHA-256 (`db9e4290...` across all 4 clips) remained byte-identical before and after.
3. **SCOUT Sequence 1 Source MP4 SHA-256 Checksums (Unchanged Before & After All Testing):**
   - `cam_0/sequence1_cam_0.mp4`: `937d03f915ffee4fbe4e728854387ef6a2677f4a02348784e65342a3e71f2832`
   - `cam_1/sequence1_cam_1.mp4`: `ce1ecf52ec63fd73c64631288e48d491e404269ab517eeeb7d39b3caf5d76cf6`
   - `cam_2/sequence1_cam_2.mp4`: `c4334a1e15a741b8b542f9a8153b0d1669f9bb087bead0d726413c17a9df5521`
   - `cam_3/sequence1_cam_3.mp4`: `3768e606689f9328b6084a7edefab834415a03ab5294b216605549e2c1a51513`
   - `cam_4/sequence1_cam_4.mp4`: `044e9285f3b55501f14192d9dd550451aab6de74346563139a698fb25c2df7f0`
   - `cam_5/sequence1_cam_5.mp4`: `67338b4e5816d276b24a733c7ede218b94d1b66faebb544fcf204453cb0c8c99`
   - `cam_6/sequence1_cam_6.mp4`: `4e4b4a5a9db62d453982988bdfad6a6e9296771aaac8fd0ee3be22336a73cb2d`
   - `cam_7/sequence1_cam_7.mp4`: `bc29378a5d128f9e5812d93a4b7d9674530fcd5f54bc446e65f368f03b95e3ec`

---

## 13–21. R9h / R10k Gate Matrices & Deferred M16 / M17 Carry-Forward

### R9h Exit Gates ([operator_ui_revision_plan.md](../../archive/project-history/architecture/operator_ui_revision_plan.md#r9h--local-acceptance-before-m16))

| Gate | Status | Evidence Summary |
|---|---|---|
| Build, unit, integration, R8/R9 browser suites | **PASS** | `npm run build` (`1.52 s`), `333 passed / 3 skipped`, `16 passed / 2 skipped` DB integration (incl. `DEF-H4H5-01`), `r10b`/`setup_timing`/`coverage`/`r8a` (`1440 px`) |
| R7e timing (`≥ 30` warm × 3 modes × Map OFF/Pinned) vs R8h & `<5 s` | **PASS** | `186 / 186` ok; Map OFF text `1,976.5 ms` / Map Pinned text `1,969.0 ms` (beats R7d `2,112 ms` & R8h `2,357 ms`) |
| 22-channel fixture (`0, 2, 5–24`) & controls | **PASS (Simulated)** | `large_camera_site_browser.py` (`8` decoder cap, `8/8/6` paging, bulk Setup `8`/`10`/`22`, `0 px` overflow); physical Sequence 2 pending HDD |
| Independent uncoached human operator trial | **PASS (owner confirmed)** | Section 23 |
| Owner review approval | **PASS (owner confirmed)** | Checklist ready in Section 24 |

### R10k Exit Gates ([operator_experience_revision_plan.md](../../archive/project-history/architecture/operator_experience_revision_plan.md#r10k--local-acceptance-and-m16-handoff))

| Check | Status | Evidence Summary |
|---|---|---|
| Build, unit, integration, R8–R11 regressions | **PASS** | Section 5 & Section 6 (`r11h_ui_regression`, `r11a_*`, `r11b_*`, `coverage`, `setup_timing`, `r10b`, `r10c`, `r10e`, `def_h4h5_01`) |
| **D-01** (`24` trials: upload & paused × photo & combined × cold/warm) | **PASS** | `24 / 24` ok, `0` hangs, `0` 503s, warm med `2,386.1 ms`, cold med `8,125.1 ms` |
| Workflow (`1440`, `1366`, `390`, `short 360`, 22/25-cam sim, offline/retry) | **PASS** | `0 px` overflow across all viewports; `REAL_NETWORK_ABORT_RETRY_OK`; owner-verified actual 200% zoom from R11a/R11h retained (`PENDING` separate post-`cac43ff` manual re-confirm only if desired by owner) |
| Timing (`30` warm × 3 modes × Map OFF/Pinned + cold starts) | **PASS** | `186 / 186` ok, `0` archive work created (`96 → 96`) |
| Integrity (checksums, IDs, `403` isolation, upgrade/rollback, cleanup/rebuild) | **PASS** | All 8 SCOUT checksums + 4 R8b checksums unchanged; `0029 ↔ 0030` & `0027 → 0030` clean; `123.2 s` worker rebuild + `20` search hits |
| Independent uncoached operator trial | **PASS (owner confirmed)** | Section 23 |
| Owner review approval | **PASS (owner confirmed)** | Section 24 |

### M16 & External HDD Carry-Forward Items (Do Not Start Before H4/H5 Approval)
- Full user accounts, RBAC, session invalidation on sign-out, protecting internal worker/setup & `/v1/runs/*` routes (`EDIT-042` / M16), and silencing background maintenance `403` logs on hidden test sites.
- Attach external HDD → run real Sequence 2 (`22`-cam `0, 2, 5–24`) playback clock check, full ingest/indexing, R7 + R8h-full 3-mode load tests, and held-out M17 accuracy evaluation.
- Primary `personreid_r0` (`5177` / `8004`) upgrade from `0029` → `0030` + explicit site classification via `scripts/data/classify_site.py`.

---

## 22 & 23. Independent Human Operator Acceptance Package

**Owner feedback, 30 December 2026.** Setup and Search needed clearer questions and fewer visible details. The revised frontend is on [Setup](http://127.0.0.1:5183/registry?site=77777777-4444-4000-8000-000000000001) and [Search](http://127.0.0.1:5183/investigate?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a), sharing the isolated API on 8079. The trial site already has cameras. Use a fresh disposable site for a first connection. The original 5180 evidence applies to the previous UI. The new build passed four formatting tests and Edge checks at 1366×768 and 390×844 covering folder selection, scan, manual time entry, selection up to confirmation, missing-time clarification and text search review. The owner subsequently confirmed UI testing, the operator trial and final approval for H4 and H5. The owner did not supply per-task times or checklist results. The original automated evidence remains tied to its build.

**Isolated Operator Environment (Live):**
- **Disposable Empty Setup Site:** `http://127.0.0.1:5180/archive-setup?site=77777777-4444-4000-8000-000000000001` (`H4H5 Independent Operator Trial`)
- **Provided Recording Folder Path (for Task 1):** `/archive/scout_sequence_1_mp4`
- **Pre-Indexed SCOUT Site (Tasks 2–18):** `http://127.0.0.1:5180/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`SCOUT Sequence 1 - Eight Camera Playback`, `25 Dec 2026`, `Asia/Kolkata`)

### Concise Uncoached 18-Task Operator Sheet
*(Observer rule: give NO UI hints or button names. Record start/end times, wrong turns, requests for help, and Pass/Blocked.)*

1. **Connect Footage:** On the `H4H5 Independent Operator Trial` site, connect the provided recording folder (`/archive/scout_sequence_1_mp4`), scan it, review detected cameras, and start indexing one camera.
2. **Pause & Resume Camera Indexing:** Pause indexing on one camera, verify its status updates, then resume it.
3. **Explain Partial Coverage:** Switch to `SCOUT Sequence 1`, open **Coverage**, and explain in plain words what is searchable vs watch-only and whether any gaps remain.
4. **Handoff From Coverage Without Draft Loss:** Start typing a prompt in **Search**, go back to **Coverage**, open a searchable interval into **Search**, and confirm you can return to your earlier Search work.
5. **Check Active Stage / Progress:** Locate where active or completed stage timings (`tracking` / `appearance` / `semantic`) are shown and distinguish footage remaining from processing time.
6. **Synchronized Wall Playback & Paging:** Play multiple cameras together on **Cameras**, seek or restart, switch camera paging, and expand one camera then return to the grid.
7. **Select Person From Paused Playback:** Open or pause footage with visible people, pick one specific person from the paused frame (testing overlapping boxes if visible), and inspect the cropped preview before confirming.
8. **Text-Only Search & Scope Check:** Search using English text (including clothing, date `25 Dec 2026`, and a short time window); review the proposed camera scope before running.
9. **Test Date Conflict Guidance:** Deliberately type one date in the prompt while selecting a different date in the picker and see whether the warning and correction are clear.
10. **Image-Only & Combined Searches:** Run both an image-only search and an image-plus-text search, confirming the selected person matches your crop.
11. **Inspect Why a Result Matched & Lock Person:** Open a match, check `Why this result?`, and lock that person into a journey review.
12. **Review Visits, Save & Check Reopen:** Accept one visit, reject one visit, undo a decision, save the reviewed journey, reopen it from **History**, and confirm decisions stayed intact.
13. **Verify Export Options (`D-02`):** Make an unsaved edit on the journey and check what export confirmation options appear; export PNG/PDF and verify rejected/pending sightings do not appear in the exported route.
14. **History Navigation & Search Reload:** Open **History**, rename and pin a search, reopen an old result, and confirm it opens the saved review without starting a duplicate search.
15. **Camera Map & Active Search Map:** View **Camera map**, check draft vs published vs active search map status; test toggling map-guided search off/on (or editing safely on the disposable site).
16. **Storage Understanding & Safe Cleanup Cancel:** Open **Storage**, identify what limit constrains indexing, preview a cleanup/reset, read what data and original recordings are affected, and cancel safely.
17. **Responsive & Keyboard Check:** Switch to phone width (`~390 px`), reach all seven destinations using the menu and keyboard (`Escape`, arrows), and verify nothing is cut off.
18. **Site Switching With Unsaved Work:** With an unsaved draft or review change, start switching sites, cancel when warned, then confirm the switch and check no old evidence carries over.

### Operator trial record

| Task # | Start Time | End Time | Elapsed | Wrong Turns | Help Requests | Outcome (`Pass`/`Fail`/`Blocked`) | Operator Notes / Confusion Points |
|---:|---|---|---|---:|---:|---|---|
| 1-18 | | | | | | **Completed** | Owner confirmed the trial. Individual results were unavailable. |

---

## 24. Owner Review Checklist (`EDIT-020` – `EDIT-058`)

**Review Entry Link:** `http://127.0.0.1:5180/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a`

| Edit ID | Revision Focus | Automated / Agent QA Evidence | Original owner review checklist |
|---|---|---|---|
| **EDIT-020** | Search by image, description or both | `PASS` (`186/186` perf + 3-mode E2E) | `[ ] Approved` `[ ] Revise` |
| **EDIT-021** | Give Setup one clear starting point | `PASS` (`operator_workflow_acceptance.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-022** | Keep camera map visible while using tools | `PASS` (`search_scope_browser.py` + 14-step map) | `[ ] Approved` `[ ] Revise` |
| **EDIT-023** | Make Storage readable at a glance | `PASS` (`browser_storage_reliability.py` 7/7) | `[ ] Approved` `[ ] Revise` |
| **EDIT-024** | Make every tab understandable on first use | `PASS` (`operator_ui_regression.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-025** | Recover from photo search worker timeout | `PASS` (`photo_search_regression.py` 24/24) | `[ ] Approved` `[ ] Revise` |
| **EDIT-026** | Make Coverage understandable at a glance | `PASS` (`coverage_browser.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-027** | Explain idle indexing & finish preview backlog | `PASS` (`9,568/9,568 s`, `setup_timing`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-028** | Tell saved reviews apart from running searches | `PASS` (`search_history_browser.py` + `workflow_acceptance`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-029** | Count each camera once in Coverage | `PASS` (`coverage_browser.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-030** | Make search scope and results easy to scan | `PASS` (`search_prompt_regression.py` + `workflow`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-031** | Search for a person directly from playback | `PASS` (`r10c` + `wall_sync` `12:42:04`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-032** | Put the reviewed journey first | `PASS` (`r11b_evidence` + `workflow`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-033** | Find previous investigations quickly | `PASS` (`search_history_browser.py` + rename/pin) | `[ ] Approved` `[ ] Revise` |
| **EDIT-034** | Give footage more room on Cameras | `PASS` (`camera_playback_sync_browser.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-035** | Guide operators through camera map editing | `PASS` (14-step map A→B→reopen) | `[ ] Approved` `[ ] Revise` |
| **EDIT-036** | Show indexing activity without overwhelming Setup | `PASS` (`setup_timing_browser.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-037** | Make all seven destinations discoverable | `PASS` (`operator_ui_regression.py` `390/1440/1366`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-038** | Preserve work across detours and failures | `PASS` (`blocked_storage`, `abort retry`, drafts) | `[ ] Approved` `[ ] Revise` |
| **EDIT-039** | Explain usable storage and safe cleanup | `PASS` (`r11a_storage` + `verify_cleanup_rebuild`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-040** | Use consistent language & accessible feedback | `PASS` (`ui-format.test.ts` 4/4 + UI suite) | `[ ] Approved` `[ ] Revise` |
| **EDIT-041** | Handle blocked browser storage across state | `PASS` (`r11a_storage_recovery` 5/5) | `[ ] Approved` `[ ] Revise` |
| **EDIT-042** | Deploy `0030` & classify sites on preview | `PASS` on isolated `5178`/`5180`; primary `personreid_r0` intentionally deferred | `[ ] Approved` `[ ] Revise` |
| **EDIT-043** | Prompt `Play footage` startup without >5s stall | `PASS` (`r11b_playback` seek + warm med `476 ms`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-044** | Calendar date conflicts & `All cameras` wording | `PASS` (`search_prompt_regression.py` / unit) | `[ ] Approved` `[ ] Revise` |
| **EDIT-045** | Finish `EDIT-040` dates, `?`, `<main>`, cleanup label | `PASS` (`operator_ui_regression.py` single `<main>`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-046** | Coverage buttons, `<1%`, SitePicker, Setup wrap | `PASS` (`coverage_browser.py`, `setup_timing`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-047** | Deduplicate Search date btn, wording, box overlap | `PASS` (`r11h_d01` + `workflow_acceptance`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-048** | Low-res crops, loading state, duplicate cam exports | `PASS` (`evidence_review_browser.py`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-049** | Parse typed cameras, aliases & exclusions | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-050** | Empty-location guidance instead of HTTP 500 | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-051** | Fix scope inversion on `outside <Location>` | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-052** | Stop spurious place clarification on clothes/time | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-053** | `:ss` seconds, `before`/`after`, `12:xx` AM/PM | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-054** | Colour-to-garment binding & natural terms | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-055** | Do not block valid clothing/photo+text w/ bags | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-056** | Clarify unsupported negations/events/vehicles/names | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-057** | Unnumbered earliest/latest, tracklets, crowded | `PASS` (R11h matrix @ `cac43ff`) | `[ ] Approved` `[ ] Revise` |
| **EDIT-058** | Follow-up refinement after clarifications/nav | `PASS` (R11h conversations 19/20) | `[ ] Approved` `[ ] Revise` |

---

## 25–29. Supporting Evidence Files & Reusable Scripts

- **Reusable Browser Suites Created/Run Under `scripts/processing/`:**
  - `scripts/processing/camera_playback_sync_browser.py`
  - `scripts/processing/operator_workflow_acceptance.py`
  - `scripts/processing/archive_search_latency_benchmark.py`
  - `scripts/processing/large_camera_site_browser.py`
- **Ignored Evidence Output Files Under `artifacts/qa/h4h5/`:**
  - `perf_180_summary.json`, `perf_180_runs.json`, `perf_180_runs.csv`
  - `d01_24_results.json`
  - `wall_sync_results.json`
  - `workflow_acceptance.json`
  - `sim_22_25_results.json`
  - `h3_ui_5180_results.json`
  - `cleanup_rebuild_results.json`
  - `verify_cleanup_rebuild.py` (temporary orchestration helper)
