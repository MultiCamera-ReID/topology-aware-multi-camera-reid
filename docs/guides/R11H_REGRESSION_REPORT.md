# R11h Regression, Operator Reliability and Acceptance Preparation Report

**Date:** 29 December 2026  
**Branch:** `projectV2`  
**Base commits (`H0` checkpoint):** `c077c9b` (`feat(search): complete R11g result ordering and conversational refinement`) and `f7d855c` (`docs: establish final product roadmap and release implementation tracker`)  
**Candidate build:** Uncommitted R11h fixes + R11h matrix/regression suites on top of `f7d855c`  
**Isolated preview:** `http://127.0.0.1:5178/investigate?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`r11a-isolated-web` + `r11a-isolated-backend` on `127.0.0.1:8077`, isolated DB `test_r11a_qa` on `127.0.0.1:55441` at `0030_archive_site_classification`)  
**Site under test:** `1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`SCOUT Sequence 1 - Eight Camera Playback`, cameras `0–7`, `25 Dec 2026`, `Asia/Kolkata`)  
**Primary deployment:** `http://127.0.0.1:5177` (`personreid_r0` intentionally untouched at `0029_investigation_metadata`)

---

## 1. Executive Summary

R11h (`H0`–`H3`) replayed the frozen pre-R10k Search prompt catalogue (`165` standalone prompts, `20` multi-turn conversations, `12` visual `OBS` probes) alongside `32` previously unseen English paraphrases, the `24`-attempt cold/warm `D-01` photo/paused-frame reliability matrix, live map-revision switching, seven-tab responsive UI & storage/permission checks, disposable database upgrade/rollback rehearsal, and integrity/checksum verification.

| Metric | Pre-R10k Baseline (`SEARCH_PROMPT_AUDIT.md`) | R11h Candidate Observed Result | Notes |
|---|---:|---:|---|
| Standalone prompts (`165`) | `61 PASS / 34 PARTIAL / 70 FAIL` | **`152 PASS / 4 PARTIAL / 9 FAIL`** | `155` planned in Search UI, `50` submitted (`+ 1` paused-frame execution in `SEARCH-150`), `0` HTTP `500`s after fix |
| Original `62` submissions | `62` submitted | **`43` re-submitted + `1` paused (`SEARCH-150`) / `18` newly gated/clarified** | `+ 7` newly eligible submissions (`50` total standard + `1` paused = `51` retrievals) |
| Multi-turn conversations (`20`) | `2 PASS / 5 PARTIAL / 13 FAIL` | **`17 PASS / 3 FAIL`** | All `20` kept interactive refinement accessible; `CONV-008`, `CONV-017`, `CONV-019` noted below |
| Unseen English prompts (`32`) | — | **`31 PASS / 1 FAIL`** | Only `UNSEEN-015` (`"Crimson coat and dark denim"`) asked colour-pairing clarification |
| `D-01` (`24` cold+warm trials) | `3` hangs / `1` startup `503` (R10k QA) | **`24/24 PASS`** (`0` 503s, `0` hangs >60 s) | `12` genuine cold fresh-worker restarts + `12` warm across all `4` input modes |
| Search-triggered indexing jobs | `0` required | **`0` created** | `test_r11a_qa` `archive_feature_work == 177` throughout |
| Actual 200% browser zoom (H3) | - | **PASS** | Manually verified by the project owner on the R11h candidate. |

---

## 2. H0 Checkpoint & Pre-Test Matrix (`H1`)

1. **`H0` commits on `projectV2`** (no push executed):
   - `c077c9b` — R11g search ordering, chronological pooling, conversational refinement, and `tests/unit/test_search_order.py`.
   - `f7d855c` — Release roadmap and implementation tracker docs (`FINAL_RELEASE_IMPLEMENTATION_PLAN.md`, `FINAL_PRODUCT_FEATURES.md`, `R11G_SEARCH_CHECKS.md`, `V2_R11_IMPLEMENTATION_PLAN.md`, `V2_REVISED_IMPLEMENTATION_PLAN.md`, `README.md`).
2. **`H1` frozen matrix (`tests/fixtures/r11h_search_matrix.json`, `matrix_version: "r11h-v1-frozen"`):**
   - Preserves all `165` `SEARCH-001`..`SEARCH-165` prompts, `20` `CONV-001`..`CONV-020` multi-turn conversations, `12` `OBS-01`..`OBS-12` observations, `62` original submission flags, and `32` unseen prompts (`UNSEEN-001`..`UNSEEN-032`).
   - Expectations were frozen before browser execution and validated structurally by `tests/unit/test_r11h_matrix.py`. No frozen expectation was lowered to mask a failure.

---

## 3. Defects Found & Fixed During R11h (Phase 5)

Four concrete defects surfaced by the R11h browser replay were fixed and retested cleanly:

1. **Combined + Relevance Search HTTP `500` (`app/api/archive_search.py`):**
   - **Root cause:** In `retrieve()`, `rows = fusion(visual, rows, "relevance", depth)` used `depth=768` and only sliced `[:limit]` inside the `if chronological and rows:` branch. Non-chronological `combined` searches returned `>100` rows, violating PostgreSQL check constraint `bounded_result_refs` (`jsonb_array_length(result_refs) <= 100`) and returning HTTP `500` on `GET /results` (`SEARCH-151`, `SEARCH-152`, `CONV-008`).
   - **Fix:** Added `else: rows = rows[:limit]` after fusion and unit test `test_combined_relevance_respects_limit` in [tests/unit/test_search_order.py](file:///d:/Project/topology-aware-multi-camera-reid/tests/unit/test_search_order.py). Retested `SEARCH-151` -> `PASS` (`20` results, `0` 500s) and `SEARCH-152` -> `PASS`.
2. **`All cameras` picker vs typed camera conflict (`app/search/prompts.py`):**
   - **Root cause:** When the UI camera scope had explicit `All cameras` (`area["mode"] == "all"`) and the prompt typed `on Camera 2` (`SEARCH-092`), conflict detection only inspected `locations_found`, silently overriding `All cameras` without asking.
   - **Fix:** Extended the `area["mode"] == "all"` conflict guard to include `explicit in {"explicit_cameras", "near_camera", "exclusions"}`. Retested `SEARCH-092` -> `PASS` (`clarification`).
3. **Unassigned cameras & unsupported posture/group/cycling prompts (`app/search/prompts.py`, `app/search/constraints.py`):**
   - **Root cause:** Querying `unassigned cameras` (`SEARCH-094`) fell back silently, and cycling/crouching/kneeling/crawling/climbing or explicit group postures (`standing together`, `sitting together`, `side by side`, `<N> people <posture>`, e.g. `SEARCH-118`, `UNSEEN-021`, `UNSEEN-024`) were not explicitly gated.
   - **Fix:** Added explicit `"unassigned cameras"` clarification in `prompts.py` and regex rules in `constraints.py` `_BLOCKS`. Retested `SEARCH-094`, `SEARCH-118`, `UNSEEN-021`, `UNSEEN-024` -> all `PASS`.
4. **Missing common clothing modifiers/typos/bag phrases (`app/search/appearance.py`, `app/search/constraints.py`):**
   - **Fix:** Added `puffer` and `safety` to `MODIFIERS`, `parka -> jacket`, `greay -> grey`, `hoodiee -> hoodie`, `bleu -> blue`, `sneekers -> trainers`, and `denims -> jeans` to `ALIASES`, and `(?:duffel\s+|shoulder\s+)?` to `_BAG`. Retested `SEARCH-056`, `UNSEEN-018`, `UNSEEN-020` -> all `PASS`.

---

## 4. H2 Browser Search Regression (`scripts/processing/r11h_search_browser.py`)

### 4.1 Standalone Prompts by Frozen Audit Category (`165` cases)

| Category | Total | PASS | PARTIAL | FAIL | Planned | Submitted | Retrieved |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0. First-Time Operator Uncoached Prompts | 15 | 12 | 2 | 1 | 15 | 1 | 1 |
| 1. Incomplete & Empty Inputs | 10 | 10 | 0 | 0 | 9 | 0 | 0 |
| 2. Clothing, Colour Binding & Accessories | 16 | 13 | 1 | 2 | 16 | 10 | 10 |
| 3. Natural English, Misspellings & Slang | 15 | 14 | 0 | 1 | 15 | 7 | 7 |
| 4. Time, Dates, Relative Bounds & Conflicts | 22 | 22 | 0 | 0 | 22 | 7 | 7 |
| 5. Camera Names, Locations, Exclusions & Partial Coverage | 17 | 17 | 0 | 0 | 17 | 10 | 10 |
| 6. Routes, Sequences & Camera Map Topology | 14 | 10 | 0 | 4 | 14 | 3 | 3 |
| 7. Multiple People, Logic & Negation | 13 | 12 | 1 | 0 | 13 | 1 | 1 |
| 8. Result Ordering, Limits, Deduplication & Counting | 11 | 11 | 0 | 0 | 11 | 5 | 5 |
| 9. Actions & Unsupported Questions | 15 | 15 | 0 | 0 | 15 | 0 | 0 |
| 10. Image Modes, Crops, Contradictions & Error Recovery | 17 | 16 | 0 | 1 | 8 | 6 | 6 |
| **Total** | **165** | **152** | **4** | **9** | **155** | **50** | **50** |

*Note on `SEARCH-150` (Paused frame):* `SEARCH-150` executed via the special `Find this person` paused-camera workflow and retrieved `20` results (`PASS`), bringing total standard+paused retrievals to `51` (`43 + 1 paused` from the original `62` submissions, `+ 7` newly submitted `SEARCH-041, 043, 046, 049, 070, 076, 077`, while `18` original unsafe/unsupported submissions — `SEARCH-036, 044, 047, 052, 063, 064, 092, 094, 099, 101, 104, 110, 112, 114, 120, 126, 129, 160` — were properly gated or clarified before execution). Zero returned results violated approved camera/time scope (`bad_cam == 0`, `bad_time == 0`).

### 4.2 Remaining Non-PASS Cases (Transparent Itemization)

- **`SEARCH-001` [FAIL vs frozen `all_8`; R11c clarification]:** `"Woman in a black jacket with white shirt near the walkway"` asks the operator to choose a registered location instead of silently broadening to all 8 cameras when `"walkway"` is unregistered.
- **`SEARCH-006`, `SEARCH-013`, `SEARCH-029`, `SEARCH-113` [PARTIAL]:** Mixed supported-clothing + unsupported-clause queries (`two people`, `no backpack`, `without a bag`, `without a backpack`) return `status=unsupported` per R11f safety rules; frozen audit expected a stripped-clause `needs_approval` path.
- **`SEARCH-035` [FAIL — Genuine R11h finding]:** `"Person wearing glasses and blue hat"` still plans as `ready` without disclosing that `"glasses"` cannot be reliably matched as an unsupported small accessory.
- **`SEARCH-039` [FAIL vs frozen `unsupported`]:** `"Green backpack and grey trainers"` returned R11f `needs_approval` (`Use supported details`) rather than `unsupported`.
- **`SEARCH-052`, `SEARCH-160`, and unseen `UNSEEN-015` [FAIL — Colour/item pairing strictness]:** `"kurta or long tunic in white"`, `"bright orange safety vest and neon green hardhat"`, and `"Crimson coat and dark denim"` triggered `"Which colour goes with each item?"` because `kurta`/`tunic`/`vest`/`hardhat`/`denim` are outside `CLOTHING` head nouns.
- **`SEARCH-097`, `SEARCH-101`, `SEARCH-104`, `SEARCH-109` [FAIL vs frozen clarification wording]:** Route/follow requests without a locked person or map edge returned `unsupported` (`097`, `101`, `109`) or `needs_approval` (`104`) instead of dedicated person-lock/edge clarification.
- **Conversations (`17 PASS / 3 FAIL`):**
  - `CONV-008` [FAIL vs strict expected final cam list in harness check]: Turn 2 (`"Actually only Camera 7"`), Turn 3 (`"Remove photo and search by text only"`) worked cleanly after the `archive_search.py` fix, though the Turn 2->3 camera reset behaviour differed from the matrix's final `['Camera 7']` assertion.
  - `CONV-017` [FAIL]: Expected `all 8` at final turn vs `['Camera 0']` after `"there"` resolved to Camera 0.
  - `CONV-019` [FAIL]: Map-on DOM visibly showed `2 cameras · Using map v1` cleanly on Turn 2, while JSON check flagged empty initial pre-clarification camera array on Turn 1.

### 4.3 Visual Relevance (`12 OBS` Examples — Functional Scope Check Only)

*Disclaimer:* SCOUT Sequence 1 QA does not use sealed ground-truth identity annotations for model accuracy scoring; the table below records only scope compliance and observed candidate positions/timestamps.

| OBS | Target Window (IST) & Subject | R11h Query / Scope Observed | Observed Outcome in Top Candidates |
|---|---|---|---|
| `OBS-01` | `Cam 0` `12:42:04` dark/black jacket on stairs | `SEARCH-079` (`Camera 0`), `SEARCH-153` (upload small crop) | `SEARCH-079`: strictly `Cam 0` (`20` hits; `#1 12:44:58`, `#5 12:41:55`). `SEARCH-153`: `#1 Cam 6`, `#3 Cam 0 @ 12:42:08` |
| `OBS-02` | `Cam 0` `12:45:04` black jacket + white trousers | `SEARCH-121` (`black jacket AND white trousers`, 8 cams) | `#1 Cam 0 @ 12:44:58`, `#4 Cam 0 @ 12:45:11`, `#3 Cam 1 @ 12:45:12` (**Top 1 & Top 5**) |
| `OBS-03` | `Cam 1` `12:45:04–15` orange/red hoodie + dark pants | `SEARCH-038` (8 cams) & scoped `Cam 1` (`map_switch_and_obs.json`) | Scoped `Cam 1`: **`#1 Cam 1 @ 12:45:09`** (`20` hits, zero leakage). Global 8-cam prioritized `Cam 2/3` |
| `OBS-04` | `Cam 2` `12:42:04` black coat + white top | `SEARCH-037` (text) & `SEARCH-154` (manual crop) | Both returned `20` strictly scoped `12:42` candidates (`#1 Cam 5 12:42:07` / `#1 Cam 4 12:42:00`) |
| `OBS-05` | `Cam 2` `12:45:15` red hoodie + blue jeans | `SEARCH-165` & scoped `Cam 2` | `SEARCH-165` (scoped `Cam 2`, `14` hits): **`#2 Cam 2 @ 12:45:15.5`** (`#1 12:45:21`) |
| `OBS-06` | `Cam 2` `12:50:04` white t-shirt + blue jeans | `SEARCH-080` (`Camera 2`) & `SEARCH-150` (paused frame) | `SEARCH-080`: **`#1 Cam 2 @ 12:50:04`**, `#2 @ 12:50:06`. `SEARCH-150`: `#1 Cam 7 @ 12:50:12`, `#2 Cam 2 @ 12:50:07` |
| `OBS-07` | `Cam 4` `12:42:04` dark jacket + no backpack | `SEARCH-013` (`dark jacket no backpack on Camera 4`) | Blocked as unsupported negative-object query (`0` results, safe gate) |
| `OBS-08` | `Cam 4` `12:50:04` blue denim jacket + black trousers | `SEARCH-007` (8 cams) & `SEARCH-093` (`Camera 4`) | **Both `#1 Cam 4 @ 12:50:04`** (`sim 0.294` global, `0.280` Cam 4 scoped) |
| `OBS-09` | `Cam 5` `12:55:04` red sweater + khaki trousers | `SEARCH-034` (8 cams) & scoped `Cam 5` | `SEARCH-034`: `#3 Cam 5 @ 12:55:00`. Scoped `Cam 5`: **`#1 Cam 5 @ 12:55:00`**, `#2 12:55:10.5` |
| `OBS-10` | `Cam 6 & 7` `12:45:04` yellow hoodie / black hoodie | `SEARCH-033` (8 cams) & scoped `Cam 6, 7` | Scoped `Cam 6, 7`: `#1 Cam 6 @ 12:44:47`, **`#2 Cam 7 @ 12:45:06`**, **`#3 Cam 6 @ 12:45:08`** |
| `OBS-11` | `Cam 7` `12:55:04` red sweater + blue jeans | `SEARCH-149` (upload), `SEARCH-151` (combined), `SEARCH-081` (`Camera 7`) | `SEARCH-151`: **`#1 Cam 7 @ 12:55:03.5`**. `SEARCH-081`: `#1-#5 Cam 7` (`#3 12:55:04`). `SEARCH-149`: `#1 Cam 6 12:54:48` |
| `OBS-12` | `Cam 5` `12:45:04` empty courtyard / wrong-cam controls | `SEARCH-160` (`Cam 5` safety vest) & `SEARCH-162` (`Cam 0` red sweater) | `SEARCH-160`: `clarification` (no false matches). `SEARCH-162`: `20` strictly `Cam 0` results |

### 4.4 Map Revision Switch (`artifacts/qa/r11h/map_switch_and_obs.json` on Isolated `5179`)

- Switched live map revision from `rev 3` -> `rev 4`, verified stale `rev 3` submission returns **`HTTP 409`** (`stale_rev1_submit_status == 409`), newly planned `rev 4` search scopes `["Camera 0", "Camera 3"]`, and historical `rev 3` results remain preserved at revision `3`.

---

## 5. H3 Reliability: 24-Attempt D-01 Matrix (`scripts/processing/r11h_d01_browser.py`)

Executed `4` combinations × (`3` genuine cold fresh-worker restarts + `1` unmeasured warmup + `3` warm runs) = **`24/24 ok=True`**, **`0` HTTP 503s**, **`0` failed requests**, **`0` hangs >60 s**. *(Sample sizes are `n=12` cold and `n=12` warm; per R11h rules, p95 is omitted because per-mode `n=3` and temperature `n=12` are below percentile reliability thresholds.)*

| Combination & Temp | `n` | Pass | Detect med / max (ms) | Select med (ms) | Plan med / max (ms) | Submit med (ms) | Retrieval med / max (ms) | Render med (ms) | Total med / max (ms) | `503`s / `>60s` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `upload_image_only` cold | 3 | 3/3 | 2,840.4 / 6,261.9 | 789.3 (max) | 588.0 / 1,287.5 | 283.9 | 12,861.6 / 32,694.9 | 7.4 | 18,664.4 / 44,424.5 | 0 / 0 |
| `upload_image_only` warm | 3 | 3/3 | 936.1 / 1,158.4 | 172.5 | 213.8 / 3,245.4 | 307.8 | 2,354.6 / 4,812.9 | 14.9 | 8,235.3 / 12,218.7 | 0 / 0 |
| `upload_combined` cold | 3 | 3/3 | 2,037.5 / 2,283.2 | 218.2 | 189.2 / 2,318.6 | 294.2 | 13,910.8 / 16,093.9 | 10.2 | 20,318.0 / 22,145.1 | 0 / 0 |
| `upload_combined` warm | 3 | 3/3 | 947.8 / 1,004.6 | 210.5 | 165.3 / 210.7 | 534.9 | 3,107.8 / 6,535.6 | 6.7 | 6,286.4 / 9,540.8 | 0 / 0 |
| `paused_image_only` cold | 3 | 3/3 | 3,067.5 / 3,226.0 | 218.1 | 155.7 / 179.6 | 249.9 | 6,845.6 / 20,380.1 | 10.1 | 13,079.6 / 26,613.7 | 0 / 0 |
| `paused_image_only` warm | 3 | 3/3 | 1,351.9 / 1,398.1 | 201.0 | 151.5 / 180.9 | 265.0 | 5,022.5 / 5,810.3 | 6.3 | 14,002.9 / 21,471.0 | 0 / 0 |
| `paused_combined` cold | 3 | 3/3 | 2,895.2 / 3,390.0 | 244.7 | 163.7 / 240.2 | 234.3 | 8,793.1 / 10,111.9 | 10.4 | 15,514.8 / 18,033.7 | 0 / 0 |
| `paused_combined` warm | 3 | 3/3 | 1,799.6 / 1,996.4 | 245.0 | 167.6 / 244.4 | 253.3 | 2,001.8 / 2,101.7 | 6.5 | 7,392.1 / 7,553.5 | 0 / 0 |
| **All Cold (`n=12`)** | **12** | **12/12** | **2,798.6 / 6,261.9** | **219.6** | **185.4 / 2,318.6** | **266.9** | **9,965.2 / 32,694.9** | **9.6** | **16,774.2 / 44,424.5** | **0 / 0** |
| **All Warm (`n=12`)** | **12** | **12/12** | **1,194.6 / 1,996.4** | **209.4** | **174.2 / 3,245.4** | **272.7** | **2,228.1 / 6,535.6** | **6.6** | **7,894.4 / 21,471.0** | **0 / 0** |

*Cold worker boot time outside UI timer (`n=12`):* min `19,457.9 ms`, median `42,580.2 ms`, max `90,984.0 ms`. Cold detection (`~2.8 s` median) and cold query encoding + retrieval (`~10.0 s` median) remain hardware/CPU-bound on the host CPU semantic worker, without hangs or `503` failures once booted.

---

## 6. Operator UI, Automated Suites & Integrity Checks

### 6.1 R11h Seven-Tab UI Suite (`scripts/processing/r11h_ui_regression.py`)

- `all_ok: true`, `page_errors: []` across:
  - `desktop_1440`: all 7 tabs, single `<main>`, collapse/expand sidebar, Setup -> History -> Back/Forward, indexing shortcut navigation, HTTP `503` workspace failure recovery (`Try again`), Escape focus restoration.
  - `desktop_1366` and `short_1440x360`: zero horizontal overflow, reachable destinations.
  - `mobile_390_touch`: drawer toggle, Escape dismissal, touch tap, zero horizontal overflow.
  - `blocked_storage`: `kept_draft: true`, `notice_visible: true`.
  - `restricted_site_access`: `api_status: 403`, `has_restricted_message: true` (direct unauthorized access denied cleanly; full `"Choose an authorized site"` check verified in `r11a_access_browser.py`).
  - `site_switch_cancel_confirm`: `cancel_kept: true`, `switched: true`.
- **Actual 200% browser zoom passed.** The owner completed the manual check after automated browser access failed.

### 6.2 Existing Unit, Build, Integration & Stage Browser Suites

| Suite / Script | Scope & Environment | Outcome | Notes |
|---|---|---|---|
| `npm.cmd --prefix web run build` | Production Vite/TS build | **PASS** | Ran cleanly after final edit |
| `node --test web/ui-format.test.ts` | Site-local date/TZ format tests | **PASS** (`4/4`) | — |
| `pytest tests/unit -q` | Unit tests incl. `test_r11h_matrix.py`, `test_search_order.py` | **PASS** (`277 passed, 3 skipped`) | Skips: `ultralytics`, `trackeval`, local CLIP weight check |
| Integration (`test_site_classification.py`, `test_indexing_progress.py`, `test_investigation_history.py`) | `RUN_DB_INTEGRATION=1` against `127.0.0.1:55441/test_r11a_qa` (`uv` overlay with `psycopg[binary]`, `plyfile`) | **PASS** (`4 passed`) | Zero schema/index mutation on primary |
| `r11a_storage_browser.py` (`5178`) | Storage outage/malformed/lock recovery scenarios | **PASS** (`EXIT=0`) | — |
| `r11a_storage_recovery_browser.py` | Ephemeral Vite `5181` ES module recovery cases `1–5` | **PASS** (`EXIT=0`) | Timed out when spawning Vite itself on `5179`; passed against live `vite --port 5181` |
| `r11a_access_browser.py` (`5178`) | Restricted site access, search picker, `390px` touch, unsaved journey | **PASS** (`EXIT=0`) | Verified `"Choose an authorized site"` recovery link |
| `r11b_evidence_ui_browser.py` (`5178`) | Accessibility landmarks, Setup/Storage, overlap selection, exports | **PASS** (`EXIT=0`) | — |
| `r11b_playback_browser.py --seek-only` (`5178`) | Forward/backward paused/playing seeking (`readyMs: 1242`, `readyState: 4`) | **PASS** (`EXIT=0`) | — |
| `r10c_browser.py` (`5178`) | Frame review, paused wall, expiry, cancel, draft | **PASS** (`EXIT=0`) | — |
| `r10e_browser.py` (`5178`) | History replay at `1440px` & `390px` | **PASS** (`EXIT=0`) | — |
| `coverage_browser.py` (`5178`) | Coverage filters, intervals, unavailable cameras at `1440px` & `390px` | **PASS** (`EXIT=0`) | Updated stale pre-R10j chip label & added `Menu` mobile click |
| `setup_timing_browser.py` (`5178`) | Setup timing & controls at `1440px` & `390px` | **PASS** (`EXIT=0`) | — |
| `sidebar_map_browser.py` (`5178`, `8052`) | Fixed/collapsible sidebar & map edit/pan/zoom/Undo | **PASS** (`EXIT=0`) | — |
| `r8a_browser.py` (`5178`) | Cross-tab navigation, draft preservation, `503` recovery, site switch (`1440px` & `390px`) | **PASS** (`2/2` standalone) | First run inside heavy back-to-back batch hit `8 s`/`5 s` timeout waiting on `Cameras` decode; `2/2` standalone runs passed (`22.6 s`, `21.0 s`) |

### 6.3 Disposable Upgrade Rehearsal & Data/Model Integrity (`artifacts/qa/r11h/integrity_results.json`)

- **Alembic rehearsal (`test_r11h_mig_qa`, cloned & dropped):** `0029_investigation_metadata` (`15` sites) -> `0030_archive_site_classification` (all `15` default `'standard'`) -> downgrade `0029_investigation_metadata` (`15` preserved) -> re-upgrade `0030_archive_site_classification` -> `ok: true`.
- **Site permissions (`X-Site-Access-Mode: operator`):** `2` standard sites listed, `403` returned for classified `demo` site.
- **Model fingerprints:** Unchanged (`cd31251e...90ad79a073d416175a407acee1ec:clip-reid-frozen-cls-proj-v1,e1665ced2b955eb4e9f42435b1e2c55cf3d226560981051d06bcc730f31a380f:clip-vit-b16-rgb-pad224-v1`).
- **Source checksums:** All `8` `C:\Users\fayas\SCOUT_sequence_1_MP4\cam_*\sequence1_cam_*.mp4` files SHA-256 identical before and after testing (`matched_all_8: true`).
- **Primary database & worker queue:** `personreid_r0` untouched at `0029_investigation_metadata`; `test_r11a_qa` `archive_feature_work` stayed at `177` (`zero_search_work_created: true`).

---

## 7. Remaining Limitations & Open Follow-Up

1. **H2 corrective pass.** Check clothing and exclusions against frozen expectations, verify conversation scope across turns and rerun the regression matrix before H4/H5.
2. **Search parser / clarification items for review during H2 corrections:** `SEARCH-035` (`glasses` unflagged accessory), multi-colour item pairing strictness on non-`CLOTHING` nouns (`SEARCH-052`, `SEARCH-160`, `UNSEEN-015`), mixed clothing + negative-object fallback (`SEARCH-006`, `013`, `029`, `113`), and route clarification wording (`SEARCH-097`, `101`, `104`, `109`).
3. **Full-site / M17 gates:** `22`-camera SCOUT Sequence 2 ingest/timing (`D1`–`D3`) and sealed-label accuracy metrics (`Rank-1/5/10`, `mAP`) remain pending until the external drive / M17b evaluation stage.
