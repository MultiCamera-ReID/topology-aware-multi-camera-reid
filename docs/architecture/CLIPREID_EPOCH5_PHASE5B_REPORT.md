# CLIP-ReID Epoch 5 — Phase 5B Live Policy Integration Report

**Recommendation:** **`CONDITIONAL GO TO PHASE 5C`**

Core live integration is verified against an isolated PostgreSQL 16 + pgvector `0.8.6` database (`scout_epoch5_phase4_db` at Alembic `0033_search_access`, `127.0.0.1:15432`) using real uvicorn FastAPI servers, real `.venv-worker` `archive_worker` processes, and real registered ViT-B/16 weights for both Epoch 5 and Frozen. All automated checks pass, including a critical Windows loopback bug uncovered and fixed during live testing (`WinError 10053` on bodyless worker `POST` calls). Production defaults (`ARCHIVE_REID_MODEL=base`) and `auto_link_enabled=false` for Epoch 5 remain unchanged. Three minor live checks remain documented as follow-ups (Section 8) before promotion: live `SemanticEncoder` text/combined HTTP execution, a live non-overlapping `too_fast` topology-conflict journey case, and full child-process tree RSS measurement.

- **Branch:** `integration/clipreid-epoch5` (base commit `53458d1`, prior Phase 5A commit `745560e`)
- **Private outputs (gitignored):** `artifacts/epoch5_phase5b/live_smoke.json`, `artifacts/epoch5_phase5b/live_pg_verification.json`, `artifacts/epoch5_phase5b/m1-check.log`, `artifacts/epoch5_phase5b/network.local.yml`, `artifacts/epoch5_phase5b/logs/`

## 1. Verified Identities

- **Frozen encoder:** `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` (`clip-reid-frozen-cls-proj-v1`)
- **Frozen policy (unchanged default, live response):** `frozen-default-v1:571a6572f062f13d484d0609d31942cc34bd8ba9949f1a8c05c3b3fae6a4e1c2` (`min_score=0.850`, `margin=0.010`, `review_min_score=0.800`, `auto_link_enabled=true`)
- **Epoch 5 encoder:** `0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e` (`clip-reid-stage2-cls-proj-v1`)
- **Epoch 5 policy (experimental opt-in):** `epoch5-conservative-v1:7408dd347730df76554b9da7b179c49b23ca93013571e69a8b19f64379f840f5` (`min_score=0.970`/`cos=0.940`, `margin=0.010`/`Δcos=0.020`, `review_min_score=0.880`/`cos=0.760`, **`auto_link_enabled=false`**, `status=experimental`)
- **Config file:** `configs/experiments/clipreid_epoch5_thresholds.yaml`

## 2. Integration Gaps Found and Fixed

1. **Missing policy propagation in live APIs (`53458d1`):**
   - Wired `resolve_archive_policy(model_id)` into `app/api/archive_search.py`, `app/api/archive_journey.py`, and `scripts/evaluation/archive_association.py`.
   - Frozen keeps legacy defaults. Stage 2 candidates fail closed (`HTTP 503` / `ValueError`) if `ARCHIVE_REID_POLICY_PATH` is unset, missing, malformed, or mismatched. Verified live: Epoch 5 API with empty `ARCHIVE_REID_POLICY_PATH` returned **`HTTP 503`**.
2. **`auto_link_enabled=false` operational enforcement (`53458d1`):**
   - `app/association/archive.py` isolates every track in its own group (`appearance_linked=False`, `topology_linked=False`, `review_only=True`) and annotates candidate pairs with confidence tiers (`high`/`medium`/`low`, symmetric worst-case runner-up check).
   - `app/api/archive_journey.py` preserves `rank_reference()` ordering while returning `policy_identity`, `auto_link_enabled=false`, `review_only=true`, and per-candidate `confidence`.
3. **Strict YAML type validation (`53458d1`):**
   - `app/association/policy.py` rejects string/int/null booleans (e.g., `"false"`), string/bool numbers, non-string IDs/statuses, and maps `yaml.YAMLError` to `ValueError`.
4. **Isolated Compose config (`53458d1`):**
   - `configs/experiments/compose.epoch5_phase4.yml` sets `ARCHIVE_REID_POLICY_PATH` for `backend-epoch5` and mounts `./configs/experiments` read-only.
5. **Windows loopback `WinError 10053` drop bug in `scripts/processing/archive_worker.py` (found & fixed during live Phase 5B testing):**
   - Sending JSON body `b"{}"` on `POST` calls to bodyless FastAPI routes (`/v1/semantic-worker/poll` and `/v1/semantic-worker/batch`) caused Windows Winsock to abort the client socket (`WinError 10053`) in **`22/50` (`44%`)** reproduced loopback probes (and `28` / `41` poll failures in the initial live Epoch 5 / Frozen worker logs). When the abort hit a popped `archive-appearance` job, the job was lost and the Frozen search timed out with `HTTP 503`.
   - Fixed `Api.request()` to send `data=b""` with no `Content-Type` header when `method == "POST"` and `body is None`, and removed `{}` from `/v1/semantic-worker/poll` and `/v1/semantic-worker/batch`.
   - Reproduced check after fix: `0/50` errors (`empty_bytes` and `none_no_ct`). Live worker logs after fix: **`0` error/trace lines** in `worker_epoch5.log`, `worker_frozen.log`, and `worker_epoch5_restart.log`.

## 3. Isolated Live Environment

- **Container:** `scout-epoch5-phase4-postgres-1` (`pgvector/pgvector:pg16`, healthy, `pgvector 0.8.6`)
- **Host/Port:** `127.0.0.1:15432` (sequential API ports `18001` Epoch 5, `18000` Frozen)
- **Databases:** `scout_epoch5_phase4_db` (Alembic `0033_search_access`, live verification) and `m1_phase5b_check` (Alembic `0033_search_access`, 29 integration tests)
- **Docker network override:** `artifacts/epoch5_phase5b/network.local.yml` (subnet `10.245.51.0/24`, created after automatic Docker pool exhaustion)
- **Registry staging:** Temporary NTFS junction `artifacts/encoders -> artifacts/replay05/registry` during live run only; verified removed after exit with `artifacts/replay05/registry` intact (`model.json` 864 B, `visual.npz` 344,608,288 B).
- **Host free RAM at live run:** `2.51 / 15.70 GiB` (API + worker pairs executed sequentially to stay safe).
- **No dev DB touched, no Docker volumes deleted, no unrelated containers stopped.**

## 4. Live PostgreSQL, Worker & End-to-End Results (`artifacts/epoch5_phase5b/live_pg_verification.json`)

Executed `scripts/evaluation/verify_phase5b_live.py` on disposable QA site `phase5b-live-1bffc16b` (`2` cameras, `8` real SCOUT tracks with real JPEG crops, `topology_revision=1`, `archive_map_search` version `1`). Both encoders ran **real ViT-B/16 inference** via real `.venv-worker` worker subprocesses leasing jobs from PostgreSQL:

| Check / Metric | Epoch 5 (`18001`) | Frozen (`18000`) |
|---|---:|---:|
| API startup time | `5.0 s` | `10.4 s` |
| Worker indexing elapsed (`8` tracks) | `18.03 s` | `69.86 s` |
| Image search cold latency (incl. worker encoding) | `3,396.38 ms` | `869.13 ms` |
| Image search warm saved-review replay latency | `922.46 ms` | `331.20 ms` |
| Returned `appearance_policy` prefix | `epoch5-conservative-v1:...` | `frozen-default-v1:...` |
| `auto_link_enabled` / `review_only` | **`false` / `true`** | `true` / `false` |
| `appearance_links` / `topology_links` | **`0` / `0`** | legacy default |
| `suggested_links` | `2` (`high=2`, `medium=0`, `low=13`) | — |
| Unique appearance groups (`n=8`) | **`8` (all isolated)** | merged per baseline |
| Topology revision / configured | `1` / `true` | `1` / `true` |
| Journey candidates / reasons | `7` (`same_camera`, `travel_prior`) | — |
| Operator review (`accepted`/`rejected`) + undo (`v0 → v1 → v2`) | **PASS (persisted)** | — |
| API + worker restart persistence (same DB, no dup vectors) | **PASS** | — |
| Fail-closed missing `ARCHIVE_REID_POLICY_PATH` | **`HTTP 503`** | N/A (legacy default) |

**Database persistence & vector isolation (`archive_model_versions` + `archive_appearance_vectors`):**

| Model Fingerprint | Preprocessing | Dims | Metric | Vector Count | Norm Min / Max |
|---|---|---:|---|---:|---:|
| `0e3ab08e2f66254b...` (Epoch 5) | `clip-reid-stage2-cls-proj-v1` | `1280` | `cosine` | `8` | `1.000000` / `1.000000` |
| `cd31251e9f8aa573...` (Frozen) | `clip-reid-frozen-cls-proj-v1` | `1280` | `cosine` | `8` | `1.000000` / `1.000000` |

- Database total size after both models indexed on the QA site: `13,245,463 bytes` (`12.63 MiB`, shared disposable DB including earlier QA sites).
- Disposable media cache (`live_media`): `127,093 bytes` (`124.1 KiB`).
- Note on process RSS: `api_rss_mib` / `worker_rss_mib` in `live_pg_verification.json` recorded `4.3 MiB` because the Windows venv `python.exe` launcher stub spawns the real child Python process; do not treat `4.3 MiB` as true model memory. Real-model single-process RSS measured by `smoke_epoch5_phase5b.py` (Section 5) is **`984.1 MiB` (Frozen)** and **`989.5 MiB` (Epoch 5)**.
- Note on live timing variance: Frozen indexing (`69.86 s`) and Epoch 5 cold search (`3,396 ms`) reflect unpinned CPU scheduling and host memory pressure (`1.9–2.5 GiB` free RAM) rather than intrinsic model speed; see uncontended Phase 4 micro-benchmark (`161.60` vs `195.82 ms/crop`) for controlled latency comparison.

## 5. Real-Model CPU Smoke Check (`artifacts/epoch5_phase5b/live_smoke.json`)

Executed `scripts/evaluation/smoke_epoch5_phase5b.py` on `9` representative tracks / `27` crops (incl. cross-camera pairs, absent track, low-confidence crop, small crop, and a deliberate `0.1 s` impossible transition):

| Metric | Frozen (`frozen-default-v1`) | Epoch 5 (`epoch5-conservative-v1`) |
|---|---:|---:|
| Model load (cold, CPU) | `5.314 s` | `3.234 s` |
| Cold single-crop query | `336.16 ms` | `254.16 ms` |
| Warm per-crop encoding | `135.98 ms` | `168.13 ms` |
| Peak RSS | `984.1 MiB` | `989.5 MiB` |
| Association + policy overhead | `7.28 ms` | `4.33 ms` |
| `auto_link_enabled` / `review_only` | `true` / `false` | **`false` / `true`** |
| Unique appearance groups (`n=9`) | `7` (2 auto-merged) | **`9` (0 auto-merged)** |
| Any pair auto-linked? | `true` | **`false`** |
| Suggested review pairs (of `18`) | `12` (`12` med, `6` low) | **`2` (`2` med, `16` low)** |
| Cross-model query rejected? | `true` | **`true`** |

## 6. Verification Matrix

| Workflow | Frozen | Epoch 5 | Evidence |
|---|---|---|---|
| Model registration | PASS | PASS | Real registry reload (`artifacts/replay05/registry/`, Phase 2 + 5B live) |
| Policy selection | PASS | PASS | Live HTTP `appearance_policy` + fail-closed `HTTP 503` when unset |
| Database initialization | PASS | PASS | Isolated PG 16 + `pgvector 0.8.6` + Alembic `0033_search_access` + `m1_phase5b_check` |
| Worker processing | PASS | PASS | Real `.venv-worker` lease, inference, publication; `0` poll errors post-fix |
| Image search | PASS | PASS | Live `PUT /search-photo`, `POST /search-plans`, `submit`, `GET /results` |
| Text search | PASS (regression) | PASS (regression) | `test_archive_ranking.py`, `test_phase4_encoder_isolation.py`; live CLIP text worker NOT TESTED (RAM bound) |
| Combined search | PASS (regression) | PASS (regression) | `test_archive_ranking.py` RRF & failed-modality tests; live combined HTTP NOT TESTED |
| Cross-camera matching | PASS | PASS | Live `associate_results` + `smoke_epoch5_phase5b.py` + `test_phase5b_live_policy.py` |
| Topology conflict | PASS (unit/smoke) | PASS (unit/smoke) | `too_fast`/`topology_conflict` verified in unit/smoke; live fixture pair overlapped (`travel_prior`) |
| Journey continuation | PASS (unit/handler) | PASS | Live Epoch 5 journey plan/evaluate (`7` candidates, `review_only=true`, ranking preserved) |
| Operator review | NOT TESTED (API focus) | PASS | Live `PUT .../journeys/{id}/review` (`accepted`/`rejected`, `version=1`) persisted in PG |
| Undo | NOT TESTED (API focus) | PASS | Live `PUT .../journeys/{id}/review` removing `accepted` (`version=2`) persisted in PG |
| API restart | NOT TESTED | PASS | Fresh Epoch 5 uvicorn reopened saved search + journey `v2` decisions intact |
| Worker restart | NOT TESTED | PASS | Fresh `.venv-worker` attached cleanly; zero duplicate vectors in PG |
| Embedding isolation | PASS | PASS | 2 distinct `archive_model_versions` rows (both 1280-d cosine), separate `archive_appearance_vectors` |
| Automatic linking guard | PASS (enabled default) | PASS (disabled enforced) | Live `unique_groups=8/8`, `appearance_links=0`, `topology_links=0`, `review_only=true` |

## 7. Tests Executed

- Live isolated DB migration & contract suite (`m1_phase5b_check`, `artifacts/epoch5_phase5b/m1-check.log`): **`29 passed, 0 failed`** (`1` deprecation warning, `29.16 s`).
- Live end-to-end PostgreSQL + real API + real worker + real ViT-B/16 (`scripts/evaluation/verify_phase5b_live.py`): **`PASS`** (`0` worker poll errors after `WinError 10053` fix).
- Targeted regression suite (`.venv-main`, `7` files after `archive_worker.py` fix: `test_threshold_policy.py`, `test_encoder_selection.py`, `test_interactive_search.py`, `test_local_access.py`, `test_archive_encoder.py`, `test_phase4_encoder_isolation.py`, `test_phase5b_live_policy.py`): **`103 passed, 1 skipped, 0 failed`** (`37.37 s`; skipped test requires local CLIP weights in `.venv-main`).
- Earlier Phase 5B `.venv-main` run covering `test_epoch5_replay.py`, `test_journey_ranking.py`, `test_archive_ranking.py`: **`78 passed, 0 failed`** (`3` torch-only tests previously verified in `.venv-worker`).
- `ruff format` and `ruff check --ignore E501` on `scripts/processing/archive_worker.py` and `scripts/evaluation/verify_phase5b_live.py`: **All checks passed**.

## 8. Remaining Limitations & Safe Restart Instructions

Documented follow-ups (non-blocking for Phase 5C rollback rehearsal, required before any production promotion):
1. Live `SemanticEncoder` (CLIP ViT-B/32) HTTP test for text-only and combined search (deferred under `1.94–2.51 GiB` free host RAM).
2. Live journey fixture with strictly non-overlapping cross-camera timestamps (`gap < 15 s` with `travel_seconds=[15, 25, 40]`) to assert `too_fast` in the live HTTP response (already verified in unit tests and `smoke_epoch5_phase5b.py`).
3. Measure full Windows child-process tree `WorkingSet64` instead of venv launcher stub PID in `verify_phase5b_live.py`.

Safe isolated restart commands (existing container is already healthy; do NOT delete volumes):

```powershell
# Re-verify isolated container status
docker ps --filter name=scout-epoch5-phase4-postgres-1

# Recreate ONLY if needed (preserving Docker network override)
docker compose -p scout-epoch5-phase4 `
  -f configs/experiments/compose.epoch5_phase4.yml `
  -f artifacts/epoch5_phase5b/network.local.yml `
  up -d postgres

# Re-run live verification (creates a disposable QA site)
& ".\.venv-main\Scripts\python.exe" `
  scripts/evaluation/verify_phase5b_live.py
```

**Phase 5C Readiness:** Live API, worker, real Epoch 5/Frozen inference, PostgreSQL + pgvector persistence & isolation, policy enforcement, `review_only`/`auto_link_enabled=false`, fail-closed `503`, review/undo, and restart persistence are all verified on the isolated stack. Proceed to **Phase 5C** (rollback rehearsal to `base`, interrupted indexing, unavailable candidate recovery) when explicitly requested.
