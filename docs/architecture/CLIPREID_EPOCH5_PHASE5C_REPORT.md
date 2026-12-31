# CLIP-ReID Epoch 5 — Phase 5C Rollback, Failure Recovery & Remaining Live Verification Report

**Recommendation:** **`CONDITIONAL GO TO PHASE 6`**

Complete rollback rehearsal (`Frozen → Epoch 5 → Frozen → Epoch 5`), interrupted indexing and expired-lease recovery, disposable-registry failure simulations and restore recovery, live `SemanticEncoder` text-only and combined search, true Windows child-process-tree RSS measurements, and controlled sequential benchmarks all **PASSED** against the isolated PostgreSQL 16 + pgvector `0.8.6` database (`scout_epoch5_phase4_db`, Alembic `0033_search_access`, `127.0.0.1:15432`) with **`0` worker errors** across all 5 live worker logs. Production defaults (`ARCHIVE_REID_MODEL=base`) and `auto_link_enabled=false` for Epoch 5 remain unchanged. Two nuances are documented honestly for Phase 6 / release review: (1) browser UI review/undo remains `NOT TESTED` because `web/dist` and `web/node_modules` are not installed in this worktree (API + DB review/undo **are** verified live), and (2) SCOUT's live association engine applies a strong soft `travel_prior` penalty (`score_delta = -0.08977`) rather than emitting a hard `"too_fast"` label for an impossibly fast `3.0 s` transition.

- **Branch:** `integration/clipreid-epoch5` (base commit `904d9b0`)
- **Private evidence (gitignored):** `artifacts/epoch5_phase5c/phase5c_verification.json`, `artifacts/epoch5_phase5c/logs/`
- **Preserved prior evidence:** `artifacts/epoch5_phase4/`, `artifacts/epoch5_phase5a/`, `artifacts/epoch5_phase5b/`, `artifacts/replay05/registry/` (untouched, `model.json` 864 B, `visual.npz` 344,608,288 B)

## 1. Baseline Snapshot (Phase 5C-1)

Created dedicated disposable QA site `phase5c-rb-dc3e1d8c` (`2` cameras, `8` real SCOUT tracks, `26` digested files — `2` recording placeholders + `24` real JPEG crops, `topology_revision=1`, `archive_map_search` version `1`). Phase 5B sites and evidence were not modified.

- **Database:** PostgreSQL 16, `pgvector 0.8.6`, Alembic `0033_search_access`, size `13,392,919 bytes` (baseline) → `13,753,367 bytes` (after both appearance models + semantic vectors).
- **Source recording SHA-256:**
  - Cam 1: `8a19cef381e55041e8ff0061330433659a565d2d33803502035eaae13dc3598d`
  - Cam 2: `6ba1f1fc23c6a4579627eadfe9fd3637e541b3d685ecb4900fa7ce63d379133b`
- **Model & policy identities:**
  - Frozen: `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` (`clip-reid-frozen-cls-proj-v1`), `frozen-default-v1:e9a5adfe7527a722427e73b17d953b11caa27d0a7914718d461ae4061821feba` (`auto_link_enabled=true`)
  - Epoch 5: `0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e` (`clip-reid-stage2-cls-proj-v1`), `epoch5-conservative-v1:7408dd347730df76554b9da7b179c49b23ca93013571e69a8b19f64379f840f5` (`min_score=0.970`, `margin=0.010`, `review_min_score=0.880`, **`auto_link_enabled=false`**, `status=experimental`)
  - Semantic: `e1665ced2b955eb4e9f42435b1e2c55cf3d226560981051d06bcc730f31a380f` (`clip-vit-b16-rgb-pad224-v1`, `512`-d cosine)
- **Baseline embedding checksums (SHA-256 over ordered owner IDs + rounded float32 embeddings, all unit norms `1.0`):**
  - Frozen (`8` vectors, `1280`-d): `e0226844aea705a5cfd98de68a16b475b0e366044e3db73bd073f19332de8dcc`
  - Epoch 5 (`8` vectors, `1280`-d): `819bef5b3056e8b7945e69a7eb8ed1f637974e3a13c48fbf70dadc3cce751e9c`
  - Semantic (`24` vectors, `512`-d): persisted cleanly under separate `archive_model_versions` row & `archive_semantic_vectors` table.

## 2. Complete Rollback Rehearsal (`Frozen → Epoch 5 → Frozen → Epoch 5`)

Executed sequentially on the **same** disposable PostgreSQL database (`scripts/evaluation/verify_phase5c_rollback.py`):

| Stage | Config | Switch/First Search | Index Reused | Ranking Exact Match | Policy / Mode | History Preserved |
|---|---|---:|---|---|---|---|
| 1. Frozen baseline | `ARCHIVE_REID_MODEL=base` | `14.45 s` (initial index) | — (created `2` appearance work rows) | baseline | `frozen-default-v1`, `auto_link=true` | Saved search + journey `v2` (`rejected`) |
| 2. Switch to Epoch 5 | `ARCHIVE_REID_MODEL=0e3ab08e...` | `25.05 s` (incl. `14.04 s` index) | Tracking reused (`2→2`) | — (Stage 2 baseline) | `epoch5-conservative-v1`, `review_only=true`, `8/8` isolated | Frozen search + journey `v2` reopened intact |
| 3. Rollback to Frozen | `ARCHIVE_REID_MODEL=base` | **`15.93 s`** | **YES** (`0` new rows, checksum unchanged) | **YES** (`== Stage 1`) | `frozen-default-v1`, `auto_link=true` | Epoch 5 history reopened pinned (`review_only=true` with policy YAML mounted) |
| 4. Reactivate Epoch 5 | `ARCHIVE_REID_MODEL=0e3ab08e...` | **`18.61 s`** | **YES** (`0` new rows, checksum unchanged) | **YES** (`== Stage 2`) | `epoch5-conservative-v1`, `review_only=true` | All `26` recording & crop SHA-256 digests unchanged |

- No duplicate `tracking` work was generated (`tracking:complete = 2` throughout).
- No duplicate `appearance` work was generated on rollback or reactivation (`appearance:complete = 4` total: `2` Frozen + `2` Epoch 5).
- Both model checksums (`e0226844...` and `819bef5b...`) remained **byte-identical** across all 4 stages.

## 3. Interrupted Indexing & Lease Recovery (Phase 5C-3)

Executed live against dedicated QA site `phase5c-rec-*` via real HTTP API + PostgreSQL:

| Scenario | Observed Result | Expected |
|---|---|---|
| Partial vectors visible while leased (`attempt=1`) | `0` vectors | `0` |
| Expired lease re-claimed by `worker-B` | `attempt=2` | `attempt=2` |
| Stale `worker-A` (`attempt=1`) publication | **`HTTP 409`** | `409` |
| Wrong dimension (`512`-d) publication | **`HTTP 422`** | `422` |
| Non-unit norm (`2.0`) publication | **`HTTP 422`** | `422` |
| Wrong `model_id` publication | **`HTTP 409`** | `409` |
| Wrong `preprocessing` publication | **`HTTP 409`** | `409` |
| Foreign `track_id` publication (nested rollback) | **`HTTP 409`**, `0` vectors persisted | `409`, `0` |
| Clean `worker-B` (`attempt=2`) completion | **`HTTP 200`**, `state=complete`, `vector_count=1` | `200`, `complete` |
| Duplicate completion attempt | **`HTTP 409`**, vector count unchanged | `409` |
| Pending Epoch 5 work after API restart + switch to `base` | Retained exact `stage2:0e3ab08e...:f6c13455...` | Pinned |

## 4. Model & Policy Failure Simulations (Phase 5C-4)

Verified strictly using disposable temporary directories/configs (`artifacts/replay05/registry/` untouched):

- **Live HTTP fail-closed checks on Epoch 5 API:**
  - Missing `ARCHIVE_REID_POLICY_PATH` → **`HTTP 503`**
  - Malformed YAML policy (`policies: [unclosed`) → **`HTTP 503`**
  - Empty policy YAML missing candidate entry (`policies: {}`) → **`HTTP 503`**
- **Disposable registry integrity checks:**
  - Missing model directory → rejected (`ValueError`)
  - Missing `visual.npz` → rejected (`ValueError`)
  - Corrupted archive / wrong SHA-256 → rejected (`ValueError`)
  - Wrong model fingerprint ID → rejected (`ValueError`)
  - Restored valid disposable archive → **recovered cleanly**
  - Tampered file after warm cache → rejected (`ValueError`)
  - Incompatible model-policy pair (`check_model`) → rejected (`ValueError`)

## 5. Deferred Phase 5B Checks (Phase 5C-5)

- **Live text-only search (`SemanticEncoder`, real `ViT-B-16.pt`):** **PASS.** Indexed `24` 512-d vectors in `15.23 s` (`free_ram_gb_before = 2.23 GiB`). Prompt `"person wearing a blue jacket"` returned `8` results (`526.57 ms` cold, `149.75 ms` warm replay).
- **Live combined image + text search:** **PASS.** Returned `8` results (`4,703.58 ms` cold, `284.54 ms` warm replay), `appearance_policy = epoch5-conservative-v1:...`, `review_only = true`, `auto_link_enabled = false`.
- **Impossibly fast transition (`gap = 3.0 s` on `[15, 25, 40] s` directed edge):** Verified in `test_phase5c_recovery.py` against live `associate_results()`. SCOUT's association scorer does **not** emit a `"too_fast"` string reason; instead it applies a strong soft `travel_prior` penalty (`travel_prior = 0.00256`, `score_delta = -0.08977`), dropping even a `cos = 1.0` match from `1.000` to `0.9102` (below Epoch 5's `min_score = 0.970`, preventing auto-link eligibility).
- **Operator browser UI:** **`NOT TESTED`** (`web/dist/index.html` and `web/node_modules` are absent in this worktree; avoided large node installs on constrained disk/RAM). Live API + DB review & undo (`v0 → v1 → v2`) **passed** across restarts and rollback.
- **Process-tree RSS helper:** Fixed in `verify_phase5c_rollback.py` (`tree_rss_mib()` sums `WorkingSetSize` across launcher + child Python processes via CIM `Win32_Process`).

## 6. Controlled Sequential Performance & Memory (Phase 5C-6)

Executed sequentially on the same `8` tracks, same query image, same database scope, with warm worker models (`n = 5` samples each):

| Metric | Frozen (`base`) | Epoch 5 (`0e3ab08e...`) | Difference |
|---|---:|---:|---:|
| API startup (warm host) | `5.37 s` | `5.28 s` | `-0.09 s` |
| Cold fresh image search (after restart) | `9,763.66 ms` | `11,006.59 ms` | `+12.7%` |
| **Warm fresh image search — median (`n=5`)** | **`582.41 ms`** | **`611.27 ms`** | **`+28.86 ms (+5.0%)`** |
| Warm fresh image search — p95 (`n=5`) | `750.05 ms` | **`696.66 ms`** | `-53.39 ms` |
| Warm saved-review replay — median (`n=5`) | `167.67 ms` | `245.42 ms` | `+77.75 ms` |
| Warm saved-review replay — p95 (`n=5`) | `396.16 ms` | `585.05 ms` | `+188.89 ms` |
| Direct pgvector SQL — median (`n=5`) | `10.91 ms` | `3.36 ms` | `-7.55 ms` |
| API process-tree RSS (2 procs) | `149.9 MiB` | `149.6 MiB` | `-0.3 MiB` |
| Worker process-tree RSS — warm (2 procs) | `594.0 MiB` | `595.0 MiB` | `+1.0 MiB` |
| Worker process-tree RSS — post-index / peak | `983.3 MiB` | `632.0 MiB` (appearance) / `1,235.2 MiB` (appearance + semantic) | — |

**Conclusion on Phase 5B timing gap:** The earlier `869 ms` vs `3,396 ms` difference was **not** a repeatable Epoch 5 regression; under identical warm sequential conditions, Epoch 5 matches Frozen within **`+28.86 ms` (`+5.0%`)** median end-to-end latency and **`+1.0 MiB`** worker tree RSS.

## 7. Verification Matrix

| Check | Result | Evidence |
|---|---|---|
| Frozen baseline | PASS | Stage 1 live snapshot (`e0226844...`, `frozen-default-v1`, `v2` review) |
| Switch to Epoch 5 | PASS | Stage 2 live (`819bef5b...`, `epoch5-conservative-v1`, `8/8` isolated) |
| Rollback to Frozen | PASS | Stage 3 live (`15.93 s`, exact ranking match to Stage 1) |
| Reactivate Epoch 5 | PASS | Stage 4 live (`18.61 s`, exact ranking match to Stage 2) |
| Frozen index reuse | PASS | `0` new rows, identical checksum `e0226844...` |
| Candidate index reuse | PASS | `0` new rows, identical checksum `819bef5b...` |
| Historical search restoration | PASS | Both Frozen & Epoch 5 saved searches reopened pinned across switches |
| Operator decision persistence | PASS | Both journeys retained `version=2` (`rejected`) across switches |
| Interrupted indexing | PASS | `0` partial vectors while leased; pending work preserved across API restart |
| Expired lease recovery | PASS | Re-claimed as `attempt=2`; stale `attempt=1` rejected `HTTP 409` |
| Missing model rejection | PASS | Disposable registry missing dir/`visual.npz` rejected (`ValueError`) |
| Corrupted model rejection | PASS | Bad SHA-256 & post-cache tamper rejected (`ValueError`) |
| Recovery after restoration | PASS | Restoring valid disposable archive passed `verified_model()` |
| Text-only live search | PASS | Real `SemanticEncoder` (`24` 512-d vecs, `8` results, `526.6 ms` cold) |
| Combined live search | PASS | Real appearance + semantic fusion (`8` results, `review_only=true`) |
| Impossible transition rejection | PASS (soft penalty) | `gap=3s < 15s` applies `travel_prior=0.00256` (`score_delta=-0.08977`, demoted below `0.970`) |
| Review-only enforcement | PASS | `auto_link_enabled=false`, `review_only=true`, `appearance_links=0`, `topology_links=0` |
| Browser review and undo | NOT TESTED | `web/dist` and `web/node_modules` absent; API + DB review/undo verified live |
| Performance comparison | PASS | Warm fresh median `582.4` vs `611.3 ms` (`+5.0%`), tree RSS `594.0` vs `595.0 MiB` |

## 8. Tests Executed & Worker Logs

- Live Phase 5C script (`scripts/evaluation/verify_phase5c_rollback.py`): **`PASS`** (exit code `0`, `3m36s`).
- Live worker logs (`wk_s1_frozen.log`, `wk_s2_epoch5.log`, `wk_s3_frozen_rollback.log`, `wk_s4_epoch5_reactivate.log`, `wk_s5_semantic.log`): **`0` error lines** across all 5 files (`2` lines each).
- Temporary junction `artifacts/encoders`: verified removed (`False`); `artifacts/replay05/registry` verified intact.
- Regression & Phase 5C test suite (`.venv-main`, 10 files: `test_phase5c_recovery.py`, `test_phase5b_live_policy.py`, `test_archive_encoder.py`, `test_phase4_encoder_isolation.py`, `test_threshold_policy.py`, `test_encoder_selection.py`, `test_archive_ranking.py`, `test_journey_ranking.py`, `test_interactive_search.py`, `test_local_access.py`): **`129 passed, 1 skipped, 0 failed`** (`10.88 s`; skipped test requires local CLIP weights in `.venv-main`).

## 9. Safe Rollback Procedure & Remaining Risks

To roll back an isolated Epoch 5 deployment to Frozen without losing either index:
1. Set `ARCHIVE_REID_MODEL=base`. Keep `ARCHIVE_REID_POLICY_PATH` pointing to `configs/experiments/clipreid_epoch5_thresholds.yaml` so previously created Epoch 5 historical searches can still be reopened safely under their pinned policy (removing it makes Epoch 5 historical results fail closed with `HTTP 503`).
2. Restart the API and worker processes.
3. Verify `/health` and confirm new plans use `frozen-default-v1` while existing `archive_appearance_vectors` for both models remain intact. Do not delete `archive_model_versions`, source footage, or `artifacts/replay05/registry/`.

**Outstanding risks for Phase 6 / release qualification:**
- Independent accuracy evaluation has **not** yet been run on the sealed `48` held-out IDs, `10` faculty IDs, or reserved Sequence 2 data (intentionally kept sealed).
- Browser UI walkthrough requires a built `web/dist` bundle (defer to combined release branch CI/smoke).
- Holding both ViT-B/16 appearance and ViT-B/16 semantic encoders simultaneously in one worker reached `1,235.2 MiB` tree RSS; low-RAM hosts (`< 2 GiB` free) should run separate roles or sequential indexing.
- All 2010s-style soft topology penalties keep impossible `3 s` transitions out of `high` confidence, but do not emit a hard `"too_fast"` rejection label. Decide in Phase 6 whether a hard minimum-travel veto is desired.
