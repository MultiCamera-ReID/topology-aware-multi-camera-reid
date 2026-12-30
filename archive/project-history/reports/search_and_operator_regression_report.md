# R11h Regression, Operator Reliability and Acceptance Preparation Report

- **Date:** 29 December 2026
- **Branch:** `projectV2`
- **Base commits:** `c077c9b` (`H0` code), `f7d855c` (`H0` docs), `fcd2388` (`R11h` initial checkpoint)
- **Candidate build:** Uncommitted R11h H2 corrective implementation + strengthened harness + `26` fresh generalization cases on top of `fcd2388`
- **Isolated preview:** `http://127.0.0.1:5178/investigate?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`personreid-regression-web` + `personreid-regression-backend` on `127.0.0.1:8077`, isolated DB `test_r11a_qa` on `127.0.0.1:55441` at `0030_archive_site_classification`)
- **Site under test:** `1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`SCOUT Sequence 1 - Eight Camera Playback`, cameras `0–7`, `25 Dec 2026`, `Asia/Kolkata`)
- **Primary deployment:** `http://127.0.0.1:5177` (`personreid_r0` intentionally untouched at `0029_investigation_metadata`)

---

## 1. Executive Summary (Original `fcd2388` vs H2 Corrective Run)

Following owner review of `fcd2388` (which completed **H1**, **H3** including manual 200% Chrome zoom, and the initial R11h pass), the H2 corrective pass strengthened the browser regression harness to validate clothing attributes, colour-garment pairing, camera exclusions, named locations, exact dates/times, clarification intents, submission eligibility, retrieval payload validity, and intermediate conversation turns against the frozen expectations; added 11 negative unit tests proving the harness rejects corrupted responses; fixed all genuine H2 search and UI conversation defects; re-executed the entire frozen catalogue (`165 + 20 + 32 + 12 OBS`) plus isolated Map-ON/unavailable/lifecycle verification; and verified `26` brand-new fresh generalization cases (`20` standalone + `6` multi-turn conversations) and post-fix `D-01` photo reliability.

| Metric | Pre-R10k (`SEARCH_PROMPT_AUDIT.md`) | Initial R11h (`fcd2388`) | Corrective H2 Run (Strict Harness) | Notes |
|---|---:|---:|---:|---|
| Standalone prompts (`165`) | `61 / 34 / 70` | `152 / 4 / 9` | **`162 PASS / 1 PARTIAL / 2 FAIL`** | 51 direct + 1 paused + 15 approved reductions = 67 retrieved (`0` scope leaks, `0` indexing jobs) |
| Original `62` submissions | `62` submitted | `43 + 1 paused / 18 gated` | **47 retrieved and 15 without submission** | 20 additional cases retrieved, including 13 approved reductions |
| Multi-turn conversations (`20`) | `2 / 5 / 13` | `17 / 3` | **`19 PASS / 1 FAIL`** | Only `CONV-017` fails against outdated frozen `expected_camera_final` (`all 8` vs leader `Camera 0`) |
| Unseen English prompts (`32`) | — | `31 / 1` | **`32 PASS / 0 FAIL`** | `UNSEEN-015` & `UNSEEN-019` fixed & verified |
| Fresh generalization (`26`) | — | — | **`26 PASS / 0 FAIL`** | `20` fresh standalone + `6` fresh multi-turn conversations |
| `D-01` reliability | `3` hangs / `1` 503 | `24/24 PASS` (`12` cold + `12` warm) | **`12/12 PASS`** post-fix warm (`24/24` preserved) | `0` HTTP `503`s, `0` hangs >60 s, `0` failed requests |
| Search-triggered indexing jobs | `0` required | `0` created | **`0` created** | `test_r11a_qa` `archive_feature_work == 177` throughout |
| Actual 200% browser zoom (`H3`) | — | Pending | **PASS (H3 preserved)** | Manually verified by project owner on R11h build |

---

## 2. Harness Strengthening (`scripts/processing/search_prompt_regression.py` & `tests/unit/test_search_matrix.py`)

`evaluate_standalone`, `evaluate_conversation`, and `_verify_result_scope` in [search_prompt_regression.py](../../../scripts/processing/search_prompt_regression.py) now reject:
1. Missing or mispaired clothing attributes (`_clothing_matches` verifies per-item colour+garment pairing instead of flat keyword presence).
2. Reversed or missing camera exclusions (`expected_exclusions`) and unresolved location names (`expected_location`).
3. Incorrect dates/times or missing `camera_id`/`observed_at`/results payload (`payload_valid`).
4. Missing clarification intent or missing `conflicts` markers (`conflict_date`, `conflict_time`, `conflict_location`, `conflict_camera_vs_all_cameras`, `ambiguous_time_meridiem`, `missing_person_and_lock_guidance`, `missing_person_and_map_edge`).
5. Skipped eligible submissions or non-indexed jobs (`indexed_only`, `queued == 0`, `leased == 0`, `submit_requests_sent == 1`).
6. Result rows violating **independently frozen** `expected_camera_scope` or `expected_time_start_ist..expected_time_end_ist` (not just the backend's own `interpretation`).
7. Intermediate turn regressions in `evaluate_conversation` (status, cameras, `input_mode`, `photo_revision` clearing, clothing, and submission scope per turn).

Eleven negative unit tests in [test_search_matrix.py](../../../tests/unit/test_search_matrix.py) verify the harness returns `FAIL` on deliberately injected wrong camera, wrong date, wrong time, missing clothing, reversed exclusion, swapped colour pairing, missing clarification, wrong ordering, skipped submission, HTTP 500 / missing-timestamp retrieval failure, and stale conversation photo/camera leakage.

---

## 3. Corrective Fixes & Root Causes (`fcd2388` -> Uncommitted H2 Closure)

### 3.1 Backend Fixes
1. **Unsupported accessories (`app/search/appearance.py`, `app/search/constraints.py` — `SEARCH-035`):** Removed `glasses` and `sunglasses` from `CLOTHING`, added `_ACCESSORY` masking (`glasses`, `sunglasses`, `eyeglasses`, `spectacles`, `watch`, `wristwatch`, `gloves`, `earrings`, `necklace`, `bracelet`, `belt`) into `omitted`. Queries with remaining clothing or photo (`"Person wearing glasses and blue hat"`) enter `needs_approval` (`Search supported details`); standalone accessory queries without clothing or photo refuse cleanly as `unsupported`.
2. **Mixed clothing + negative bag/group-count (`app/search/constraints.py`, `app/search/prompts.py` — `SEARCH-013`, `029`, `113`):** Added `_NEGATIVE_CARRY` (e.g. `no backpack`, `without a bag`, `without a shoulder bag`, `not carrying anything`) before `_NEGATIVE`, and `_GROUP_COUNT` (guarded by `_QUANTITY_PREFIX` so `"top 5 people"` / `"earliest 10 people"` stay result counts!) masking group counts into `omitted`. When supported clothing/photo remains (`"Black jacket without a bag"`, `"Two people wearing blue jackets"`), offers explicit `needs_approval`; when absent (`"Two people walking down the stairs"`, `"Person leaving..."`), refuses safely; pure clothing negations (`"Not wearing black coat"`, `"Red top and no hat"`) stay `unsupported`. Moved vague pronoun check (`anything`, `something`, `suspicious`, `whatever`) in `prompts.py` to scan `supported.lower()` instead of raw `lower`.
3. **Clothing vocabulary, typos, plurals, compound colours & contradiction detection (`app/search/appearance.py` — `SEARCH-043`, `052`, `115`, `160`, `UNSEEN-015`, `019`, `FRESH-001`, `010`):** Added `"blak"`, `"hardhat"`, `"polo"`, plural garment nouns (`shirts`, `hoodies`, `coats`, `sweaters`, etc.), `"crimson"`/`"olive"`/`"charcoal"`/`"cream"`/`"tan"`/`"burgundy"`, standalone `"denim"` -> `"jeans"`, `"navy blue"` compound shade, `<color1> and <color2> striped|checked|patterned <garment>`, trailing `in <color>` across alternatives (`"kurta or long tunic in white"` -> `"a white kurta or a white long tunic"`), and mutually contradictory same-garment colours (`SEARCH-115` `"bright red jacket and a bright blue jacket"` -> `clarification`).
4. **Spelled-out camera numbers (`app/search/prompts.py` — `SEARCH-055`):** Added `_WORD_NUMBERS` (`zero`..`ten`) to `_camera_scope` so `"camera four"` resolves strictly to `Camera 4` instead of expanding silently to all 8 cameras.
5. **Route & journey clarifications (`app/search/prompts.py` — `SEARCH-097`, `101`, `104`, `109`):** Extended route detection to both `from X to Y` and `between X and Y` (`len(endpoints) >= 2`), checking `map_enabled` and actual active graph connectivity (`topology_edges`). Guided `"Where did this person go next?"` / `"Follow|Trace|Track person..."` to person search + `Lock person` clarifications instead of generic `unsupported`.
6. **Anaphoric references & photo removal (`app/search/prompts.py`, `app/search/refinement.py`, `app/api/search_plans.py` — `CONV-008`, `CONV-017`):** Added anaphoric context words (`that`, `this`, `same`, `previous`, `prior`, `area`, `place`, `location`, `camera`, `text`, `photo`, `image`, `picture`) to `LOCATION_WORDS_TO_IGNORE`; inherited unambiguous prior cameras or clarified ambiguous `"that camera"`/`"there"` after `all_site_cameras`; supported `"Remove photo and search by text only"` cleanly in `refine_prompt` and `describe_input` (`drops_photo`, clearing `photo_revision`).

### 3.2 Frontend Fixes (`web/search-plan.tsx`, `web/photo-picker.tsx`)
1. **`CONV-008` camera scope persistence & photo detachment:** Synced narrowed `camera_scope` into `cameraFilter` after follow-ups (matching `setFrom`/`setUntil` sync) so clicking `Remove` and updating the prompt keeps `Camera 7` and time range; added `attachment.detach()` and `text-only` / `remove photo` follow-up support without firing a full draft wipe.
2. **`CONV-019` `Update proposal` fix & map-change check:** Fixed `submit()` (`pending !== "Review scope"`) so `Update proposal` re-plans via `POST /search-plans` instead of sending literal `"Review scope"` to `/follow-up`; checked `GET /v2/sites/{site}/topology/search` when `workspaceActive` returns to Search so UI immediately flags `mapChanged`.
3. **Anaphora & disclosure through results (`CONV-017`, `SEARCH-035`):** Extended `SearchPlan` statistic follow-up check to all anaphoric phrases (`there`, `that camera`, `same place`, `same location`, `that area`, `previous camera`) and rendered `Excluded from this search: ...` inside the submitted live results panel (`saved?.omitted`).

---

## 4. Individual Resolution of All 17 Original Non-Pass Cases

| Case ID | Prompt | Frozen Expected Behaviour | Previous (`fcd2388`) | Corrective H2 Behaviour | Root Cause | Classification | Status |
|---|---|---|---|---|---|---|---|
| `SEARCH-001` | `Woman in a black jacket with white shirt near the walkway` | Search all 8 cams | `FAIL` (`clarification` on `"walkway"`) | `clarification`: asks operator to choose a registered location | Unregistered word `"walkway"` must clarify instead of broadening to all 8 cameras | **B. Incorrect / outdated frozen expectation** (`C. Safe clarification`) | Documented (`FAIL` vs frozen `all_8`; safe UI behaviour) |
| `SEARCH-006` | `Two people walking down the stairs at 12:42` | Partial reduce | `PARTIAL` (`unsupported`) | `unsupported`: no clothing/photo described, cannot verify group count or walking | No supported clothing/photo exists to reduce to | **D. Unsupported model capability** (+ **B.** no reducible clothing in prompt) | Documented (`PARTIAL`) |
| `SEARCH-013` | `Guy wearing dark jacket no backpack on Camera 4` | Partial reduce (`Cam 4`, `dark jacket`) | `PARTIAL` (`unsupported`) | `needs_approval` -> consent -> `Camera 4`, `"a dark jacket"`, `17` hits | Negative bag was flat-blocked by `_NEGATIVE` | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-029` | `Black jacket without a bag` | Partial reduce (`black jacket`) | `PARTIAL` (`unsupported`) | `needs_approval` -> `omitted: ['without a bag']`, consent -> `20` hits | Same `_NEGATIVE` block on bag negation | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-035` | `Person wearing glasses and blue hat` | Partial reduce (`blue hat`, caveat `glasses`) | `FAIL` (silent `ready`) | `needs_approval` -> `"a blue hat"`, `omitted: ['wearing glasses']`, consent -> `20` hits | `glasses` was inside `CLOTHING` without gating | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-039` | `Green backpack and grey trainers` | `unsupported` | `FAIL` (`needs_approval`) | `needs_approval` -> `"grey trainers"`, `omitted: ['Green backpack']`, consent path works | R11f intentionally made clothing+bag reduced-scope rather than flat refusal | **B. Incorrect / outdated frozen expectation** (`C. Safe partial approval`) | Documented (`FAIL` vs outdated `unsupported`) |
| `SEARCH-052` | `kurta or long tunic in white` | `person_search` (`white kurta/tunic`) | `FAIL` (colour-pairing clar) | `ready`: `"a white kurta or a white long tunic"`, `20` hits | `in <color>` after `or` left `[white]` orphaned | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-097` | `Where did this person go next?` | `clarification` (`Lock person`) | `FAIL` (`unsupported`) | `clarification`: run person search or open History and select `Lock person` | `limitations` used instead of `clarifications` | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-101` | `Person moving between Camera 3 and Camera 6` | `clarification` (`map edge` + person) | `FAIL` (`unsupported`) | `clarification`: `"No active camera map connection links these cameras..."` (`Cam 3, 6`) | Route regex only checked `from..to`, not `between..and` | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-104` | `Red jacket moving between Camera 2 and Camera 4` | `clarification` (`map edge` + `red jacket`) | `FAIL` (`needs_approval`) | `clarification`: `"No active camera map connection..."`, `"a red jacket"`, `Cam 2, 4` | Same `between..and` route gap | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-109` | `Follow person leaving Staircase` | `clarification` (`Lock person`) | `FAIL` (`unsupported`) | `clarification`: `Camera 0`, guidance to search + `Lock person` | `"leaving"` event block preempted follow-person clarification | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-113` | `Someone in white shirt without a backpack` | Partial reduce (`white shirt`) | `PARTIAL` (`unsupported`) | `needs_approval` -> `"a white shirt"`, `omitted: ['without a backpack']`, consent -> `20` hits | Same `_NEGATIVE` block on bag negation | **A. Genuine implementation defect** (fixed) | **PASS** |
| `SEARCH-160` | `bright orange safety vest and neon green hardhat` | `person_search` (`Cam 5` empty -> `0` hits) | `FAIL` (colour-pairing clar) | `ready`: `"a bright orange safety vest and a neon green hardhat"`, `Cam 5`, `0` hits | `"hardhat"` missing from `CLOTHING` | **A. Genuine implementation defect** (fixed) | **PASS** |
| `UNSEEN-015` | `Crimson coat and dark denim` | `person_search` | `FAIL` (colour-pairing clar) | `ready`: `"a crimson coat and dark jeans"`, `20` hits | `"crimson"` & standalone `"denim"` not handled | **A. Genuine implementation defect** (fixed) | **PASS** |
| `CONV-008` | Photo+`red sweater` -> `Focus on Camera 7` -> `Remove` photo + `red sweater blue jeans` | Final `Camera 7`, `text` | `FAIL` (expanded to all 8 cams) | `PASS`: `final_cameras=['Camera 7']`, `mode='text'`, `app='a red sweater and blue jeans'`, `20` hits | Narrowed follow-up camera scope wasn't synced into `cameraFilter` | **A. Genuine implementation defect** (fixed) | **PASS** |
| `CONV-017` | `Most crowded camera...` -> `Find people in red jackets there` | Matrix prose: leading cam (`Cam 0`); frozen field accidentally had `all 8` | `FAIL` (got `Camera 0`) | Returned **`['Camera 0']`** (`240` tracklets leader), `"a red jacket"`, `20` hits | Frozen `expected_camera_final` contradicted `expected_followup`; general anaphora (`in that area`, `same place`, `previous camera`) also fixed | **B. Incorrect frozen expectation** (`expected_camera_final`) + **A** fixed anaphora | Documented (`['Camera 0']` verified; `FRESH-CONV-002..005` PASS) |
| `CONV-019` | `Yellow hoodie near Staircase` -> enable Map v1 -> replan | `['Camera 0', 'Camera 2']`, `Using map v1` | `FAIL` (got `[]`) | **`['Camera 0', 'Camera 2']`**, `Using map v1`, `20` hits on isolated `test_r11h_map_qa` | `Update proposal` called `/follow-up` `"Review scope"`, UI didn't poll `topology/search`, harness didn't toggle map | **A + E** (UI bug + harness fixed & tested on `5179`) | **PASS** |

*Newly exposed & resolved during strengthened corrective run:* **`SEARCH-043`** (`blak -> black`), **`SEARCH-055`** (spelled `"camera four"` previously expanded silently to all 8 cams -> now strictly `Camera 4`), **`SEARCH-115`** (contradictory `"bright red jacket and a bright blue jacket at the same time"` now clarifies), **`SEARCH-117`** (plural normalization), **`UNSEEN-013`** (excluded location assertion), **`UNSEEN-019`** (`polo` added to `CLOTHING`), **`FRESH-001`**, **`FRESH-010`** (plural garments), **`FRESH-CONV-001`** (`text`/`photo` words after `"by"` ignored in location check).

---

## 5. Corrective Category & Fresh Generalization Breakdown

### 5.1 Standalone (`165` frozen cases — `artifacts/qa/r11h/h2_corrective_*.json`)

| Category | Cases | Pass | Partial | Fail | Direct | Paused | Approved reduction | Retrieved |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0. First-Time Operator Uncoached Prompts | 15 | 13 | 1 | 1 | 1 | 0 | 4 | 5 |
| 1. Incomplete & Empty Inputs | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2. Clothing, Colour Binding & Accessories | 16 | 15 | 0 | 1 | 9 | 0 | 5 | 14 |
| 3. Natural English, Misspellings & Slang | 15 | 15 | 0 | 0 | 8 | 0 | 3 | 11 |
| 4. Time, Dates, Relative Bounds & Conflicts | 22 | 22 | 0 | 0 | 7 | 0 | 0 | 7 |
| 5. Camera Names, Locations, Exclusions & Partial Coverage | 17 | 17 | 0 | 0 | 10 | 0 | 0 | 10 |
| 6. Routes, Sequences & Camera Map Topology | 14 | 14 | 0 | 0 | 3 | 0 | 0 | 3 |
| 7. Multiple People, Logic & Negation | 13 | 13 | 0 | 0 | 1 | 0 | 2 | 3 |
| 8. Result Ordering, Limits, Deduplication & Counting | 11 | 11 | 0 | 0 | 5 | 0 | 0 | 5 |
| 9. Actions & Unsupported Questions | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 0 |
| 10. Image Modes, Crops, Contradictions & Error Recovery | 17 | 17 | 0 | 0 | 7 | 1 | 1 | 9 |
| **Total** | **165** | **162** | **1** | **2** | **51** | **1** | **15** | **67** |

The previous total of 53 mixed direct and consent-based submissions. The saved results contain **67 unique standalone cases with completed retrieval** and **67 submit requests** after replacing earlier attempts with the latest executed result per ID. Result polling, conversations, unseen prompts, warm-ups and duplicate test runs are excluded. The old logs do not separately count HTTP polling requests.

| Original submission flag | Direct | Paused | Approved reduction | No submission | Total |
|---|---:|---:|---:|---:|---:|
| Yes | 44 | 1 | 2 | 15 | 62 |
| No | 7 | 0 | 13 | 83 | 103 |

Of the original 62, 45 retrieved directly or from a paused frame. Another two, SEARCH-035 and SEARCH-047, retrieved only after consent. Seven additional cases retrieved directly and 13 more after consent. SEARCH-150 is counted once. The earlier planned count was removed because several specialized UI checks do not record a plan flag.

Reproduce from the repository root using local browser outputs. Supply files in execution order. The script rejects missing cases and incomplete retrievals.

```powershell
python scripts/processing/search_regression_summary.py artifacts/qa/r11h/h2_corrective_main.json artifacts/qa/r11h/h2_corrective_retest.json artifacts/qa/r11h/h2_corrective_map.json
```

### 5.2 Unseen (`32/32 PASS`) & Fresh Generalization (`26/26 PASS` — [search_fresh_prompts.json](../../../tests/fixtures/search_fresh_prompts.json))

- **`32/32` existing unseen (`UNSEEN-001`..`032`)** passed (`page_errors=0`).
- **`26/26` new fresh cases (`FRESH-001`..`020` + `FRESH-CONV-001`..`006`)** passed, verifying generalized handling of typos (`blak hoodiee`, `greay`), compound shades (`navy blue jacket`), patterned garments (`black and white striped shirt`), workwear (`hard hat`), trailing `in olive`, unsupported accessories (`sunglasses`, `gloves and a wristwatch`), negative carry (`without a shoulder bag`, `not carrying anything`), group counts (`three people wearing white shirts` vs `not wearing a black coat`), location exclusions, `between Cam 0 and Cam 5`, journey guidance, `All cameras` vs prompt conflict, exact-seconds ordering (`earliest 3`), follow-up `"Remove photo and search by text only"` retaining `Camera 7`, and unambiguous vs ambiguous anaphoric location inheritance (`that area`, `same time`, `previous camera`, `same place`, and clarifying `"that camera"` when prior scope was all 8 cameras).

---

## 6. Visual Relevance (`12 OBS`), Isolated Map Lifecycle & Post-Fix `D-01`

1. **`12 OBS` retrieval checks (`artifacts/qa/r11h/h2_corrective_main.json`):** Every executable `OBS` probe stayed 100% within approved camera/time scope (`bad_cam == 0`, `bad_time == 0`, `frozen_bad_cam == 0`, `frozen_bad_time == 0`):
   - `OBS-01`: `SEARCH-079` `20` Cam 0 hits (`#1 12:44:58`, `#5 12:41:55`); `SEARCH-153` `#3 Cam 0 @ 12:42:08`.
   - `OBS-02`: `SEARCH-121` `#1 Cam 0 @ 12:44:58`, `#4 Cam 0 @ 12:45:11`.
   - `OBS-03`: `SEARCH-038` global `20` hits (`Cam 2/3/0`), scoped `Cam 1` in `map_switch_and_obs.json` `#1 Cam 1 @ 12:45:09`.
   - `OBS-04`: `SEARCH-037` & `SEARCH-154` `20` hits in `12:42` window.
   - `OBS-05`: `SEARCH-165` strictly `Cam 2` `14` hits (`#1 12:45:21`, **`#2 12:45:15.5`** exact!).
   - `OBS-06`: `SEARCH-080` **`#1 Cam 2 @ 12:50:04`**, `#2 @ 12:50:06`; `SEARCH-150` paused frame `#1 Cam 7 @ 12:50:12`, `#2 Cam 4 @ 12:49:47`.
   - `OBS-07`: `SEARCH-013` now safely enters `needs_approval` -> consent -> **`17` strictly `Camera 4` hits**!
   - `OBS-08`: `SEARCH-007` & `SEARCH-093` both **`#1 Cam 4 @ 12:50:04`**.
   - `OBS-09`: `SEARCH-034` `#3 Cam 5 @ 12:55:00`; scoped `Cam 5` `#1 @ 12:55:00`.
   - `OBS-10`: `SEARCH-033` `20` hits (`12:45`); scoped `Cam 6, 7` `#1 Cam 6 12:44:47`, `#2 Cam 7 12:45:06`, `#3 Cam 6 12:45:08`.
   - `OBS-11`: `SEARCH-151` **`#1 Cam 7 @ 12:55:03`** (`0` 500s); `SEARCH-081` **`#3 Cam 7 @ 12:55:04`**; `SEARCH-149` `20` hits.
   - `OBS-12`: `SEARCH-160` (`Cam 5` empty control) **`0` hits** (`ready`, `result_count=0`); `SEARCH-162` `20` strictly `Cam 0` hits.
2. **Isolated map lifecycle (`artifacts/qa/r11h/map_state_checks.json` on disposable `test_r11h_map_qa`, dropped cleanly):**
   - Verified map disabled (`Camera 0`), map enabled `rev 1` (`['Camera 0', 'Camera 2']`), missing edge (`Camera 3 <-> Camera 6` -> `"No active camera map connection links these cameras..."`), `rev 1 -> rev 2` publish, stale `rev 1` submit -> **`HTTP 409`**, **`Update proposal`** button cleanly replans via `POST /search-plans` (`rev 2`, `['Camera 0', 'Camera 3']`), and simulated unavailable map (`HTTP 409` alert rendered cleanly).
3. **Post-fix `D-01` reliability (`scripts/processing/photo_search_regression.py --warm-only`, `artifacts/qa/r11h/d01_corrective_warm.json`):**
   - Preserved `24/24 PASS` cold+warm baseline (`d01_24_results.json`), plus **`12/12 PASS`** post-fix warm trials across all `4` modes (`upload_image_only`, `upload_combined`, `paused_image_only`, `paused_combined`) against the live worker on `8077` (`detect` med `1,041.0 ms`, `select` med `118.2 ms`, `plan` med `143.5 ms`, `submit` med `228.9 ms`, `retrieval` med `3,348.6 ms`, `render` med `6.2 ms`, `total` med `6,494.7 ms`, `0` 503s, `0` hangs).

---

## 7. Remaining Limitations & Dependencies
- **Model-dependent boundaries (deferred to M17 / R13 / R15):** Fine-grained accessories (glasses, sunglasses, watches, gloves, belts), carried bags/backpacks, missing-object negation (`without a bag`), group counts, temporal activity/events (`walking`, `loitering`), unique person deduplication, identity accuracy benchmarks (`Rank-1/5/10`, `mAP` on sealed labels), and 22-camera Sequence 2 full-site checks (`D1`–`D3`) remain documented limitations and future gates.
- **Frozen matrix reference quirks preserved:** `SEARCH-001`, `SEARCH-006`, `SEARCH-039`, and `CONV-017`'s `expected_camera_final` are documented in Section 4 without weakening frozen fixtures.

## 8. Final H2 verification on the working tree above `fcd2388`

The owner verified actual 200% browser zoom. H3 remains complete.

- Fixed singular watch and wristwatch recognition. Added consent checks for 17 accessory forms and a control for the verb in "Watch Camera 2".
- The server interprets mode changes once. The browser detaches the selected reference only after a text-only review is accepted. A negated removal preserves the photo. Image-only clears the description, and missing inputs or conflicting instructions require correction.
- [Four new Edge conversations](../../../tests/fixtures/search_photo_modes.json) completed 19 live retrievals with a real photo. The checks covered Camera 7, an explicit move to Camera 3, the original 12:54-12:56 Asia/Kolkata window, negated commands and both single-input modes.
- Reproduced the section 5 totals from the main run and a disposable map-enabled clone. The clone supplies five environment-dependent standalone cases and CONV-019. The map-off run alone cannot test the map-on transition. All 67 completed standalone retrievals passed the camera, time, payload and indexed-only checks. The isolated work count stayed at 177.
- During the first cloned map run CONV-019 observed HTTP 410. The old listener could accept a different review's result. Request-ID matching on replay observed a previous result during the new submission. The initial 410 cannot be attributed conclusively. A second clone also had an expired image response and a 504 on SEARCH-102 while a ranking query ran for over 58 seconds. Mount the actual preview evidence folder read-only and run ANALYZE on the disposable database after restore. The final clone passed 5/5 standalone, CONV-019 and the revision-change, stale-submit and unavailable-map checks. No timeout was increased.
- Unit tests passed 332 with 3 optional skips (Ultralytics, TrackEval and local CLIP weights). The isolated site, indexing and history integration suites passed 4/4. Frontend build and four formatter tests passed. The Starlette test client emitted a deprecation warning.

### Reproduction

Use an isolated eight-camera preview with an active query worker, Edge and Playwright. Local browser artifacts and image fixtures stay outside Git. The following commands assume PowerShell at the repository root. Use a new output directory for each run to retain the earlier evidence.

```powershell
$env:PYTHONPATH = '.;artifacts/browser_test'
$qa = 'artifacts/qa/r11h'
$runner = 'scripts/processing/search_prompt_regression.py'
python $runner --fresh tests/fixtures/search_fresh_prompts.json --out "$qa/closure_main.json"
python $runner --fresh tests/fixtures/search_photo_modes.json --only PHOTO-1,PHOTO-2,PHOTO-3,PHOTO-4 --out "$qa/closure_modes.json"
python scripts/processing/photo_search_regression.py --warm-only --url http://127.0.0.1:5178 --api http://127.0.0.1:8077 --out "$qa/closure_d01.json"
```

On a separate disposable clone on ports 5179 and 8078, enable a published Camera 0 to Camera 2 connection, retain an unindexed site and use a dedicated query worker. Set `$unindexed` to that site's ID. CONV-019 changes the search map preference during this test.

```powershell
python $runner --url http://127.0.0.1:5179 --api http://127.0.0.1:8078 --map-url http://127.0.0.1:5179 --map-api http://127.0.0.1:8078 --unindexed-site $unindexed --only SEARCH-095,SEARCH-101,SEARCH-102,SEARCH-104,SEARCH-107,CONV-019 --out "$qa/closure_final_map.json"
python scripts/processing/search_regression_summary.py "$qa/closure_main.json" "$qa/closure_final_map.json"
```

### Reliability and decision

All 12 repeated warm D-01 trials completed across uploaded and paused images with and without text. End-to-end median was 14.9 seconds and maximum was 47.6 seconds. The three paused combined trials took 47.6, 43.6 and 39.2 seconds. Some tests overlapped other suites. These timings describe the local run and should be measured again on the acceptance machine. The previous 24 cold and warm trials remain historical evidence.

An additional SEARCH-150 receipt check timed out waiting 25 seconds for a response during concurrent suites with about 120 MB of free RAM. It passed in the main suite and again independently after the other jobs finished. The standalone receipt checks for direct and consent-based paths also passed. Keep memory pressure and paused search latency visible in operator acceptance. Run the browser suites sequentially on this machine.

The final standalone reconciliation used `closure_main.json` and `closure_final_map.json`. Including the supplemental `closure_receipts.json` followed by `closure_paused.json` produces the same totals. The earlier failed clone runs are retained separately. The harness now records the receipt for paused and approved searches, matches the submitted request ID, and reports unrelated responses separately.

**Decision.** H2 complete for local acceptance. H3 remains complete. Preserve the four frozen expectation discrepancies in section 4. Owner review and commit precede H4 and H5 on the same build. Full-site and formal accuracy gates remain open.
