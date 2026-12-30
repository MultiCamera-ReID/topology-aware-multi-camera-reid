# R11 — Operator reliability and Search correctness

**Proposed implementation plan · 29 December 2026 · projectV2**
Use the [release tracker](../../../docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md) for current progress. Finish R11a-h before combined R9h and R10k acceptance. Complete [Git handoff G1-G4](../../../docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#git-handoff-before-m16) after both recorded passes and before M16.

[Main roadmap](../../../docs/architecture/archive_platform_implementation_plan.md) · [R10 acceptance](operator_experience_revision_plan.md) · [Owner edits](../../../docs/guides/EDIT.md) · [Search audit](../reports/SEARCH_PROMPT_AUDIT.md)

## What the operator should experience

If an operator types “Red jacket and blue jeans on Camera 7 from 12:55:00 to 12:55:10 on 25 December 2026”, the review shows Camera 7, the site's local date, a ten-second interval and both garment descriptions. The application reports how much of those ten seconds is searchable. It searches only that intersection. A conflicting picker value opens a choice. An unknown camera opens a correction. Missing coverage opens a coverage explanation. None of these cases can silently become an all-camera or all-day search.

## Baseline and release order

The audit used R10j commit `6a36f3d` plus local changes. Record the actual diff, frontend build, API version, migration, access mode, worker roles, model fingerprints and site fixture before reproducing it. Preserve the pending sidebar, picker, browser tests and both review documents. Keep their checkpoints separate from implementation. The owner verified actual browser zoom at 200%. A smaller viewport gives separate layout evidence.

| Recorded baseline | Pass | Partial | Fail | Interpretation |
|---|---:|---:|---:|---|
| 165 standalone prompts | 61 | 34 | 70 | 155 planned, one planning HTTP 500 and nine client or recovery cases |
| 20 conversations | 2 | 5 | 13 | Preserve missing follow-up controls as failures. Distinguish attempted turns from turns sent to the server |
| 62 submitted searches | 62 retrieved | — | 0 retrieval failures | Completion alone says nothing about correct scope or identity |

Use the audit as a frozen baseline. Its overlapping defect counts cannot be added to calculate unique failures. The 12 OBS checks are operator observations. A matching camera and time may still contain a different person. Keep retrieval quality separate from availability, timing and parser correctness.

| Stage | Depends on | Deliverable and exit decision |
|---|---|---|
| R11a | R10j working tree | Reliable startup and explicit site access on both fresh and upgraded installations |
| R11b | a | Usable playback, controls and evidence across the seven tabs (code, strict 5×5 & 10×10 diagnostics, timeline seek fix, R10c compatibility & Playwright regressions verified; R11b updated-build 200% zoom verified by the owner; uncommitted for review) |
| R11c | a, b | Shared interpretation contract and exact camera/location resolution |
| R11d | c | Time parsing, conflicts and review consistency |
| R11e | c, d | Paired appearance phrases and an indexed retrieval comparison |
| R11f | c–e | Supported, reduced and unavailable requests handled explicitly |
| R11g | d–f | Ranking, statistics and recoverable conversations |
| R11h | a–g | Repeatable baseline comparison and a candidate for R9h/R10k |

Work in this order. Give each stage a focused regression, implementation, evidence entry and separate commit. Keep application and test changes together. Record any failure with a reproducible case, owner and retest condition. Do not mark a dependent stage passed on a simulated result when its gate requires live execution.

## Edit traceability

Each edit has one owning stage. Use the complete related-case lists and acceptance wording in EDIT.md alongside these representative checks. SEARCH and CONV numbers refer to the audit. UI-only findings use the operator walkthrough.

| Edit | Stage | Main change surface | Required proof |
|---|---|---|---|
| EDIT-041 | a | Archive shell, workspace, map and journey storage | Denied storage still permits startup, map edit and lock |
| EDIT-042 | a | Registry, migration 0030 and deployment | Legacy upgrade, explicit classification, standard picker and restricted deep link |
| EDIT-043 | b | Play footage and media delivery | Camera 2 at 12:45:00 decodes within two seconds and permits frame selection |
| EDIT-044 | d | Prompt and picker reconciliation | Nine conflict probes, SEARCH-015/024/076, explicit All cameras |
| EDIT-045 | b | Shared formatters, landmarks, cleanup and exports | One active main landmark, clean separators and accessible action names |
| EDIT-046 | b | Coverage, site picker, Setup | Small positive coverage, usable controls and 390 px alignment |
| EDIT-047 | b | Search clarification and photo selection | Audit §2.7, one date action and correct overlapping crop |
| EDIT-048 | b | Journey loading, evidence and export | Slow load, low resolution, expired image and duplicate camera labels |
| EDIT-049 | c | Camera resolver and effective scope | SEARCH-079–082, 087–088, 165 and CONV-001 |
| EDIT-050 | c | Empty location handling | SEARCH-085 returns clarification without creating work |
| EDIT-051 | c | Location exclusion | SEARCH-086 excludes Staircase throughout retrieval |
| EDIT-052 | c | Place recognition | SEARCH-001/010/043/048/059 and CONV-007 |
| EDIT-053 | d | Clock grammar and time boundaries | SEARCH-057/063/064/069–072 and CONV-004 |
| EDIT-054 | e | Attributes, text query and embedding reuse | SEARCH-030/031, 035/036 and OBS-01–12 |
| EDIT-055 | f | Partial person requests | SEARCH-002/027/111/152 and CONV-002 |
| EDIT-056 | f | Unsupported requests | SEARCH-112/119/136–139/148 and CONV-009 |
| EDIT-057 | g | Sort, limits, duplicates and statistics | SEARCH-123/124/126/129/131–133 and four sorting/count probes |
| EDIT-058 | g | Follow-ups, History and Back | Every CONV-001–020, especially 003, 004 and 007 |

## One interpretation from prompt to results

**Architecture decision.** Extend the local English parser with typed fields, bounded vocabulary normalization and explicit validation. Reuse the existing planner and indexed-only retrieval. A longer collection of whole-prompt exceptions would leave conflicts between time, camera and clothing rules unresolved. A local language model would introduce memory, latency and evaluation costs on the same CPU used for indexing. Reconsider a hybrid extractor only after measuring remaining unsupported paraphrases on unseen examples. Any future extractor must feed the same deterministic validator. No cloud API, extra model or vector database is required for R11.

### Proposed internal contract

Keep the existing wire fields and introduce an additive, versioned interpretation in `archive_processing_plans.interpretation`. Keep the validated execution scope in the existing `scope`. The following is an illustrative reviewed request, with a placeholder for the registered UUID. Existing response envelopes remain authoritative.

```json
{
  "interpretation_version": 2,
  "intent": "person_search",
  "input_mode": "text",
  "time": {
    "zone": "Asia/Kolkata",
    "start": "2026-12-25T07:25:00Z",
    "end": "2026-12-25T07:25:10Z",
    "source": "prompt"
  },
  "camera_scope": {
    "included_camera_ids": ["<camera-7-uuid>"],
    "excluded_camera_ids": [],
    "source": "prompt"
  },
  "appearance": [
    {"garment": "jacket", "color": "red"},
    {"garment": "jeans", "color": "blue"}
  ],
  "unsupported": [],
  "conflicts": [],
  "sort": "relevance",
  "limit": 20
}
```

- **Parse once.** In `app/search/prompts.py`, record recognized spans, alternatives, negations and unconsumed meaningful clauses. Resolve known cameras, places and times before generic preposition rules. Preserve original text for display. Never infer an identity from a description.
- **Merge explicitly.** In `app/search/refinement.py`, represent keep, add, replace and remove separately. Preserve source per field (prompt, picker, Coverage, inherited or confirmed choice). Intersect compatible constraints. Ask before replacing conflicting ones. Unknown, explicitly empty and unspecified scopes are different states.
- **Validate server-side.** In `app/api/search_plans.py`, share the resolver across `plan_prompt`, `refine_prompt` and `revise_scope`. Check the authorized site, current registry, source bounds, map preference, photo revision, capability and index coverage. Use half-open UTC intervals internally. Preserve both requested and searchable intervals. Apply exclusions after map expansion. A requested route must preserve order and travel constraints or ask for clarification.
- **Review and submit.** Keep clarification and unsupported responses usable without a plan ID. Render the backend's resolved fields, missing coverage and limitations in `web/search-plan.tsx`. Mirror the existing execution flag and preview permission. Any unresolved requirement disables submission. Each material change invalidates the old review. Submit the reviewed plan ID once. Recheck scope, expiry, photo and map versions in `app/api/archive_search.py`. Return a recoverable conflict for stale plans. Never silently replan a submitted request.
- **Retrieve and replay.** Restrict both appearance and text candidates before ranking. Preserve the original map revision and evidence in History and journey replay. Keep photos transient under existing expiry rules. Never store raw photos or bearer references in the contract, browser storage, URLs or test reports.
- **Compatibility.** Read older plans without version 2 using the existing fields. Keep saved results replayable. If an old unsubmitted plan lacks enough information to enforce scope, require a fresh review. Prefer additive fields and optional request properties. Deploy paired API/UI builds and test old clients. No new schema is planned beyond existing migration 0030. No archive reindex is planned.

## Implementation stages

### R11a — Browser stability and site access

**First task.** Add a failing Edge regression that denies both storage getters before page load. Open the root and an explicit authorized site. Switch tabs, collapse and expand the sidebar, edit a map connection, lock a result and return from History. Repeat with only one store denied and with writes failing after successful reads.

1. Audit `web/archive.tsx`, `web/workspace-active.ts`, `web/topology-map.tsx` and all draft/reference consumers. Guard access to the storage object itself as well as reads, parsing, writes and removal. Use session-memory fallback scoped to the current site. Discard it on confirmed site switch or session end. Explain temporary persistence loss once. Cancelled switches retain drafts.
2. Inventory authorized site UUIDs and classifications. Rehearse backup, restore and 0029 → 0030 on a disposable clone. Legacy rows default to standard. Use `scripts/data/classify_site.py` with explicit UUIDs and reviewed kinds. Never classify by name. Confirm operator mode with `ARCHIVE_ALLOW_TEST_SITES=0` after administration. Verify `app/api/main.py`, `app/api/registry.py` and site-owned resource routes.
3. Verify the deployed frontend and API together. Check the operator response header, picker, restricted deep links and direct access. API denial returns 403. The UI explains the restriction and offers a clean site selection. No fallback into another site's investigation. Record primary deployment separately and obtain approval before modifying owner data or classifications. Keep the deployment item open until verified there.

**Exit.** Zero uncaught storage errors or cross-site evidence. Actual 200% browser zoom and a short desktop must retain access to navigation and controls. Test mobile touch, keyboard picker, unsaved switch cancellation and Back. **Recovery.** Restore the recorded classifications and matching backup/build on the rehearsal installation. A schema downgrade discards classification metadata. Keep a pre-change inventory.

**R11a verification evidence (2026-12-29; committed as `d571d4f`; prior commits `ce0ef33`, `6a9bce7`).**
- **Browser storage reliability (`EDIT-041`):** Added [web/browser-storage.ts](../../../web/browser-storage.ts) with getter/read/write/remove/enumeration/JSON guards, preserved tombstones across `clearStoragePrefix`, pending-prefix reconciliation (`syncPending`) on recovery, session write mirror fallback (`sessionValues`), and site-scoped in-memory session fallback across `web/archive.tsx`, `web/workspace-active.ts`, `web/topology-map.tsx`, `web/search-plan.tsx`, `web/registry.tsx`, `web/recording-picker.tsx`, `web/person-lock.tsx`, `web/camera-graph.tsx`, and `web/src.tsx`, plus a single dismissible persistence-unavailable notice. Verified `scripts/processing/browser_storage_recovery.py` (`case1` failed-remove -> outage -> `clearStoragePrefix` -> recovery, un-enumerated unseen keys/map drafts, outage write preservation, failed enumeration/reads, repeated site switches — all PASS) and `scripts/processing/browser_storage_reliability.py` (`both_blocked`, `local_blocked`, `session_blocked`, `write_failed`, `site_switch_isolation`, `malformed_values`, `ui_lock_recovery` — all PASS) against `http://127.0.0.1:5178`.
- **Site access & isolated `0030` rehearsal (`EDIT-042`):** Added explicit `ARCHIVE_ALLOW_TEST_SITES=0` defaults in `docker-compose.yml` and `.env.example`, plus `403`/`404` `"Choose an authorized site"` recovery link in `web/archive.tsx`. Rehearsed fresh `alembic upgrade head` (`0030`), `0029` rollback, and re-upgrade on disposable `test_r11a_fresh`, and `0029 -> 0030` (all 15 legacy rows defaulted to `'standard'`), `0029` downgrade, and re-upgrade on cloned `test_r11a_qa`, followed by explicit UUID classification via `scripts/data/classify_site.py`. Verified `npm --prefix web run build`, `pytest tests/unit` (`180 passed, 3 skipped`, including 85-route OpenAPI `403` check in `tests/unit/test_site_access.py`), `RUN_DB_INTEGRATION=1 pytest tests/integration/test_site_classification.py tests/integration/test_indexing_progress.py` (`3 passed`), and Edge Playwright regressions (`browser_storage_recovery.py`, `browser_storage_reliability.py`, `site_access_browser.py`, `workspace_navigation_browser.py`, `sidebar_map_browser.py`, `setup_timing_browser.py` — all PASS against isolated operator preview `http://127.0.0.1:5178`).
- **Actual 200% browser zoom & deployment status:** Actual 200% browser zoom verification is **PASS — manually verified by the project owner**. R11a local verification is complete. Primary database `personreid_r0` (`127.0.0.1:55441`) and preview `http://127.0.0.1:5177` remain intentionally deferred at migration `0029` until owner promotion of `0030` and primary site classifications. Proceeding to `R11b`.

### R11b — Playback and evidence

- Trace `web/archive.tsx` Play footage, `web/camera-wall.tsx`, `web/paused-frame.tsx` and the playback endpoint. Measure click, first byte, metadata, seek, first decoded frame and play rejection. Check range handling, codec, offsets and competing wall decoders before choosing a fix. Keep exact camera/time and a visible retry. Enable Find this person only for a decoded paused frame.
- Run five cold and five warm opens of Camera 2 at 12:45:00 on the local fixture. Record individual times, median and worst. Require readyState ≥ 2 and positive video width in under two seconds for the reference case. Verify play, pause, crop and return without shifting time. Exercise missing footage and slow delivery.
- Apply `web/ui-format.ts` to remaining Setup, map, paused-frame, report and export labels. Preserve precision for boundaries. Fix accidental question-mark separators. Expose one main landmark across mounted tabs, preserve work and make Preview cleanup match its accessible name. Test keyboard, screen reader labels and printed output.
- In Coverage and Setup, make buttons discoverable, show positive fractions below 1% as “<1% searchable”, retain true zero and show 100% only at completion. Check the right-aligned picker chevron, bulk buttons and wrapping at 390 px.
- In `web/photo-picker.tsx` and Search, remove the duplicate date action, align confirmation wording and keep a visible numbered fallback for overlaps. On Camera 0 at 12:42:13.100 compare the selected box, expanded preview and submitted crop by pointer, touch and keyboard. A click must never submit a neighbouring person.
- In `web/journey-review.tsx` and `web/archive-journey-report.tsx`, show loading immediately, distinguish loaded crops below 48 px from missing or expired evidence, and disambiguate camera names with location or short ID in diagrams. Inspect actual PNG and print/PDF output.

**Exit.** Pass all five stage-b rows (`EDIT-043`, `EDIT-045`–`EDIT-048`) in the traceability table across desktop and narrow screens (`EDIT-044` is assigned to `R11d`). Restore prior UI components individually if needed. Preserve stored decisions, video URLs and offsets.

**R11b verification evidence (2026-12-29, uncommitted on `projectV2` atop `d571d4f` against isolated `0030` preview `http://127.0.0.1:5178`).**
- **Host & fixture context:** 13th Gen Intel Core i5-13500H (16 logical CPUs), D: ~10.24 GB free (~9.53 GiB), isolated `personreid-regression-backend` (`127.0.0.1:8077`) + `personreid-regression-web` (`127.0.0.1:5178`) + PostgreSQL `test_r11a_qa` (`0030`), primary `personreid_r0` untouched at `0029`; SCOUT Sequence 1 eight-camera archive (`1c239d67-8175-4d63-a8c0-9b4db5de2f4a`).
- **Playback performance & timeline seeking (`EDIT-043`):**
  - *Root cause:*
    1. `Watch` ([web/archive.tsx](../../../web/archive.tsx)) always hit `/v2/sites/{site}/archive/{id}/playback` synchronous re-encode (`io.BytesIO()`), while `syncStreamReady()` repeatedly corrected `video.currentTime` toward initial `offset` on `seeked`/`loadeddata`/`canplay` (reverting native +30 s forward seeks from `321.60 s` to `291.50 s`).
    2. All 8 SCOUT Sequence 1 MP4s have faststart `moov` at byte `32` (`59.7–71.6 KB`), **25.0 s GOP spacing (`250` frames at `10 fps`)** (~`40.7 MB`/GOP), and high bitrate (`sequence1_cam_2.mp4` `1.78 GiB`). Seeking to `291.4 s` requires reading/decoding `~27 MB` (`164` frames) from the `275.0 s` keyframe (`byte 444,379,939`). Under `16 MiB` seek chunks (`2 MiB / 16 MiB`), Edge had to issue two sequential `16 MiB` `206` requests (`444,366,848-` + `461,144,064-`); testing `512 KiB` initial chunks reduced metadata TTFB (`33.1 ms`) but caused Edge to issue an extra speculative `32 MiB` read at `bytes=524288-` on `5/10` runs (`1541–1560 ms`). Keeping `2 MiB` at byte 0 and raising `start > 0` to `32 MiB` covers the `~27 MB` GOP seek span in a single `206` transfer without triggering `t=0` speculative pre-buffering.
    3. Reading `32 MiB` at `444 MiB` directly on Windows NVMe took **`34.6 ms`**, whereas `os.pread` of the same `32 MiB` inside Docker Desktop over the Windows→WSL2 9P bind-mount took **`2,846.6 ms`** (an ~`82×` bind-mount overhead on cold 9P reads; warm 16M pread `298.3 ms`), while single-worker Uvicorn + non-keepalive Nginx proxy (`artifacts/r11a-nginx.conf`) serialized concurrent 8-camera `CameraWall` tile connections over HTTP/1.1. Recommended production Linux deployment: place archive footage on native container/host Linux filesystem (`ext4`/`xfs`/local NVMe) rather than Windows→WSL2 9P bind-mounts, enable Nginx upstream keepalive / HTTP/2, run multi-worker Uvicorn, and prefer `<= 2–4 s` GOP keyframe intervals when encoding/recording.
  - *Fix:* Routed `Watch` to `/stream` (`preload="metadata"`) with automatic `/playback` fallback (`native !== false`), switched fallback encode to `ultrafast`/`zerolatency`, suspended background `CameraWall` live decoders while `dialog.viewer` is open (`suspendLive={viewerOpen}`) and staggered multi-tile grid mounts (`(index + 1) * 150 ms`), updated `stream_recording` open-ended range chunks to `2 MiB` at byte 0 and `32 MiB` for `start > 0`, tracked explicit `pendingSeek` / `correctedPending` refs in `Watch` so initial and button seeks apply without overriding native user seeks (updating `offset` and slider position on `seeked`/`pause`/`ended`), added retry/loading recovery on `Watch`, and fixed `usePresentation()` ([web/paused-frame.tsx](../../../web/paused-frame.tsx)) so `Find this person` enables only on a decoded paused frame (`readyState >= 2 && videoWidth > 0 && !seeking && paused`).
  - *Diagnostics (`artifacts/r11b_perf_diag.py`, Camera 2 `12:45:00`, `10` fresh `new_context()` cold + `10` warm):*
    - With `2 MiB / 16 MiB` (`settle=0 ms`): Cold (`n=10`) `2330, 1465, 1817, 1928, 1417, 1156, 1236, 1173, 1157, 1301 ms` (`min=1156, med=1359.0, max=2330 ms`, `90.0% < 2s`, all `2` seek requests = `32.0 MiB`); Warm (`n=10`) `529, 490, 525, 424, 360, 384, 449, 388, 648, 547 ms` (`min=360, med=469.5, max=648 ms`, `100.0% < 2s`). At `settle=800 ms`: Cold (`n=10`) `654, 451, 2397, 524, 562, 1966, 464, 568, 691, 651 ms` (`min=451, med=609.5, max=2397 ms`, `90.0% < 2s`); Warm (`n=10`) `351–669 ms` (`med=409.5 ms`, `100.0% < 2s`).
    - With `2 MiB / 32 MiB` (`settle=0 ms`): Cold (`n=10`) `1460, 981, 1735, 1058, 998, 881, 1013, 1085, 1072, 929 ms` (`min=881, med=1035.5, max=1735 ms`, **`100.0% (10/10) < 2s`**, single `32.0 MiB` seek request at `bytes=444366848-`, `clk->req=90.4–258.0 ms`, `meta=85–138 ms`, `seekDur=751–1596 ms`); Warm (`n=10`) `539, 528, 358, 370, 370, 567, 369, 367, 296, 324 ms` (`min=296, med=369.5, max=567 ms`, **`100.0% (10/10) < 2s`**).
  - *Regression gate (`scripts/processing/playback_performance_browser.py`, strict per-run `< 2000 ms` on all 5 cold + 5 warm):* Baseline pre-R11b (`artifacts/r11b_playback_bench.py`): cold `8018 ms` median, warm `5768 ms` median. Post-final-fix `5×5`: cold (`n=5`) `1388, 960, 1183, 911, 1008 ms` (`min=911, med=1008, max=1388 ms`, **`100.0% < 2s`**); warm (`n=5`) `495, 686, 420, 950, 491 ms` (`min=420, med=495, max=950 ms`, **`100.0% < 2s`**); initial seek-suite open `1028 ms`.
  - *Timeline seeking (`scripts/processing/playback_performance_browser.py`):* Verified forward +30 s paused (`291.1 -> 321.1 s`, persisted after 2.4 s wait), backward -15 s paused, multiple consecutive seeks, seek while playing, start/end boundary seeks, `Return to event` / `Earlier` / `Later` / `Jump to`, `Find this person` advancing timestamp + cancel preserving exact paused time (`<= 0.05 s`), buffering recovery, `404` retry, and `415` converted `/playback` fallback. Updated [scripts/processing/playback_photo_handoff_browser.py](../../../scripts/processing/playback_photo_handoff_browser.py) to test both native `/stream` canvas capture (zero `/frame` requests) and `415` converted `/playback` `/frame` error/retry recovery.
- **Dates, landmarks, Coverage, Setup, Photo overlap & Journey evidence (`EDIT-045`–`EDIT-048`):**
  - *Landmarks & non-remounting:* Consolidated workspace landmark to a single outer `<main className="arcWorkspace">` in [web/archive.tsx](../../../web/archive.tsx), removing tag swaps (`main` ↔ `div`) across `Registry`, `SearchPlan`, `StoragePanel`, `Past`, and `TopologyMap` so paused playback (`Watch`) and drafts survive navigation cleanly without nested `<main>` landmarks.
  - *Dates & controls:* Applied `formatSiteDateTime` / `formatSiteDateTimeWithMs` / `formatSearchablePercent` ([web/ui-format.ts](../../../web/ui-format.ts)) across Setup (`web/archive-setup.tsx`, `web/indexing-panel.tsx`), maps (`web/map-generation.tsx`, `web/map-updates.tsx`, `web/map-versions.tsx`), paused source timestamps (`web/search-plan.tsx`), and journey exports (`web/archive-journey-report.tsx`); removed `?` separators, standardized `"Storage"` link in Setup, aligned `Search indexed footage` heading/button, and deduplicated `"Set date and time"` / `"Set location"` via `"Choose date and time"` / `"Choose location"` inside `.plan-result`.
  - *Coverage, Setup & mobile (`EDIT-046`):* Added explicit button styling in [web/coverage-view.css](../../../web/coverage-view.css), fixed `.arc .desk .bar > span` in [web/registry.css](../../../web/registry.css) and `.siteTrigger span` in [web/archive.css](../../../web/archive.css) so the mobile `390 px` site-picker chevron remains right-aligned, and rendered `<1% searchable` vs `0%` / `99%` / `100%` accurately.
  - *Photo overlap & Journey exports (`EDIT-047`, `EDIT-048`):* Sorted `.person-outline` z-order inversely by area ([web/photo-picker.tsx](../../../web/photo-picker.tsx)) with preview-first guard on overlapping box clicks, preserving `Choose number N` touch/desktop/keyboard selection and 1:1 `Enlarged preview` ↔ `selected` ↔ submitted crop alignment; added `Loading saved journey…` and `EvidenceCrop` states (`loading`, `<48 px` distant-crop indicator, `Image unavailable or expired`) in [web/journey-review.tsx](../../../web/journey-review.tsx); fixed `cameraLabeler` in [web/archive-journey-report.tsx](../../../web/archive-journey-report.tsx) so duplicate camera names are qualified with location or short ID across export previews, PNGs, and multi-page PDFs (visually inspected `artifacts/qa/r11b-export-preview.png`, `r11b-export-test.png`, and `r11b-export-test.pdf`).
- **Verification & zoom status:** `npm --prefix web run build` PASS (`1.56s`); `pytest tests/unit -q` PASS (`182 passed, 3 skipped`, including `2 MiB / 32 MiB` range-chunk unit tests in `tests/unit/test_archive_media.py`); post-final-edit Playwright regressions PASS (`scripts/processing/playback_performance_browser.py`, `scripts/processing/evidence_review_browser.py`, `scripts/processing/playback_photo_handoff_browser.py` with scoped `ARCHIVE_ROLE=text` worker on `8077`, plus earlier post-fix passes of `browser_storage_reliability.py`, `site_access_browser.py`, `browser_storage_recovery.py`, `sidebar_map_browser.py`, `setup_timing_browser.py`); `git diff --check` clean (LF warnings only). The project owner manually verified the updated R11b interface at **200% browser zoom**.

#### Playback follow-up after owner zoom verification

The initial local diagnostic measured 2,189 ms median and 8,215 ms worst across five fresh browser contexts. The server now reads the initial 2 MiB range in 128 KiB blocks and subsequent open-ended 32 MiB seek ranges in 512 KiB blocks. This reduces the number of mounted-file reads per full seek range from 512 to 64. A trial with larger seek reads and a trial delaying grid previews gave no consistent gain.

Two consecutive full Edge runs on Camera 2 at 12:45 passed the individual two-second checks, including opening from Search, native seeking, retry and converted playback recovery. Each row includes five fresh browser contexts and five warm opens in milliseconds.

| Run | Fresh browser | Warm | From Search |
|---|---|---|---|
| 1 | 1844, 994, 791, 900, 779 | 573, 406, 1095, 352, 346 | 685 |
| 2 | 1438, 1020, 763, 610, 702 | 449, 475, 331, 349, 703 | 711 |

The host filesystem cache was shared between runs. Repeat on the deployment storage and full camera wall during acceptance. The earlier intermediate build took 2,788 ms on one Search-to-Cameras open.

### R11c — Camera and place scope

Start by extending `tests/unit/test_prompt_planning.py` and testing the API with eight cameras, Camera 0 at Staircase, an empty location, two ambiguous names and a second site. The current `_locations` path and manual camera review need one resolution rule.

1. Resolve whole registered names and unambiguous aliases such as Camera 0, cam 2 and cam_7 against the site's registry. Never treat a number as a list position. Preserve zero. Resolve Camera 1 independently of Camera 10. Prompt for ambiguous or unknown names, including Camera 99. Lists use union. Explicit exclusions subtract from the allowed set. Distinguish “outside Staircase” from a registered location named “Outside Staircase”.
2. For an explicitly empty location, return HTTP 200 with clarification, disabled execution and “No cameras are assigned to R2 demo entrance. Choose another location or assign cameras in Setup.” Keep Coverage-origin bounds. Before building a processing preview, stop on an empty intersection. Preserve explicit All cameras as a positive choice.
3. Reserve camera, time, appearance and action phrases before matching free-form locations. Test “in dark jacket”, “in a navy jumper at noon”, typos and genuinely unknown places. Validate near/from/to against the active revision. Explain missing map support and avoid widening a route to unconstrained search.

**Exit.** Camera 7 from 12:54 PM to 12:56 PM on 25 Dec returns only Camera 7 evidence. Outside Staircase resolves to cameras 1–7 on the fixture. Assert exact ID sets in review, persisted scope, submission, statistics and returned rows. Test exclusions after expansion, manual edits and a stale map switch. **Recovery.** Revert the resolver and require new reviews for incompatible pending plans. Preserve historical results.

#### R11c local verification on the eight-camera preview

- Search now offers **Set location ? Choose cameras** before review. The API intersects selected cameras with the prompt and Coverage restrictions. Unknown camera numbers, empty intersections and unassigned locations require clarification. Manual revisions reject excluded cameras and stale map versions.
- Edge on port 5178 selected Camera 7 alone. The isolated API returned 20 Camera 7 results for ?person in red sweater on cam_7? and 20 results excluding Camera 0 for ?person in red sweater outside Staircase? from 12:54 to 12:56 on 25 December 2026, Asia/Kolkata. The second plan persisted seven camera IDs. Camera 7 statistics, follow-up narrowing, empty location, Coverage conflict and manual exclusion checks passed.
- The frontend build passed. The unit suite passed 184 tests with three optional dependency skips. The subsequent focused run passed 13 tests including a simulated map change and foreign camera ID. The live site had map search off. Nearby expansion was exercised with fixture edges. Route requests require clarification because endpoint matches alone cannot establish travel order.
- Keep the earlier R11b performance exception visible. A repeat run measured one fresh-browser opening at 2,242 ms. The owner verified the final R11b zoom check.

### R11d — Date and time reconciliation

Extend `_time_window`, `_clock`, `_local_time`, API `_filters` and the existing time/location override controls. Parse English month names, ISO dates, site-local relative dates, exact seconds, noon, midnight, before/after and ranges with or without “from”. Freeze the reference instant for tests and a review. A clock-like token that fails parsing requires clarification.

**Proposed defaults.** Explicit picker and ISO clocks use 24-hour notation. Treat a dated zero-padded 12:55:00–12:55:10 range as noon, consistent with EDIT-053. For ambiguous conversational times such as “around twelve”, offer AM/PM choices and request missing bounds. Resolve a single-sided bound against the existing reviewed interval or ask for the other bound. Clarify ambiguous numeric dates, invalid local times and unclear day rollover. Keep midnight, explicit next-day ranges and daylight-saving transitions in tests.

**Exit.** On the audit fixture the ten-second example resolves to 07:25:00–07:25:10 UTC. Verify the start is included and the end excluded. A typed 24 December against a 25 December picker must offer “Use prompt” and “Use selection”. Exercise both choices and the corresponding location conflict. Re-run all nine probes. Verify the selected fields, chips, persisted scope and results agree. No unparsed clock can expand to a day. **Recovery.** Fall back to an explicitly reviewed picker interval when automatic parsing is unavailable. Retain original prompt text.

#### R11d local verification

R11b and R11c were committed as `709585e` and `6a2cbf9`. The planner reads English calendar dates, unambiguous numeric dates, local relative dates, second-level intervals, noon and midnight. Dates without a year use the current site year. A late evening start (18:00 or later) followed by a time before 06:00 rolls over to the following day. Other reversed times require clarification. A single clock needs another boundary. Before and after narrow an existing interval. A resolved conflict requires a new review.

The local Edge check ran Use prompt and Use selection for both time and place. The isolated API passed seven date/time conflicts and two location conflicts reconstructed from the audit descriptions. The original phase2_results.json was unavailable. Camera 7 returned eight observations in the persisted 07:25:00?07:25:10 UTC interval on 25 December 2026. One observation was exactly at the start and the latest was at 07:25:09. The retrieval SQL uses an exclusive end. The full unit run passed 187 tests with three optional skips. After further parser checks, the focused prompt and photo tests passed 25 cases.

### R11e — Preserve clothing descriptions through retrieval

`_attributes` sorts colours and garments separately. `query_description` then concatenates them. Swapping the colours can therefore produce identical encoder inputs. Fix this loss before judging model quality.

- Preserve ordered garment phrases, shades, modifiers, unknowns and their source spans. Normalize bounded aliases such as jeens, tshrt and jacet. Keep legacy flat summaries readable. Represent unresolved alternatives explicitly. Bind a correction to its intended item. Ask when the association is ambiguous.
- Generate text from reviewed positive pairs, for example “a person wearing a red jacket and blue jeans”. Preserve the photo query path. Inspect `query_vectors`, `scripts/processing/archive_worker.py` and the semantic model fingerprint. Include the normalized phrase and interpretation version in any query cache key.
- Compare the old and proposed query descriptions on identical indexed candidates. Record exact text, vector similarity, rank and camera/time for both colour swaps and all 12 OBS probes. Verify different text vectors and demonstrate a changed ranking on a discriminating fixture. If the SCOUT rankings are identical, keep that acceptance result open and diagnose separately. Never manufacture rank differences.
- This changes the text query only. Keep stored semantic and appearance vectors, dimensions, preprocessing and distance metrics compatible. If the gallery encoder must change, stop and document a separate versioned migration, capacity budget, parallel index and rollback decision before reindexing.

**Exit.** All known pairings survive review, follow-ups and encoding. Compare top-1/5/10 outcomes with baseline under the same scope and report regressions case by case. **Recovery.** Restore the previous query formatter and invalidate only affected query caches. Keep M17 training separate.

#### R11e local verification

Implemented EDIT-054 using ordered, versioned appearance tokens with source turns and offsets, bounded aliases, a visible review phrase and targeted follow-up corrections. Unresolved alternatives require clarification. Legacy plans retain the flat fallback. This is a bounded English vocabulary. Unsupported clauses and explicit partial acceptance remain R11f work.

The [Sequence 1 retrieval comparison](../reports/clothing_retrieval_check.md) reproduced the original collision, then found distinct vectors and different rankings from rank 2 across 3,349 tracks. Camera/time proximity improved on eight positive probes and regressed on OBS-01, OBS-02 and OBS-05. Human or labelled accuracy verification remains open. No gallery changes or reindex required.

Local checks passed for both swapped reviews and OR clarification in Edge, four follow-up API cases, the frontend build and 208 unit tests with three optional skips.

### R11f — Explain unsupported and partial requests

Use `interpret`, `get_capabilities`, `plan_prompt`, `refine_prompt` and the Search review to classify each meaningful clause as executable, ambiguous or unsupported. Apply these proposed product rules equally to initial queries and follow-ups.

| Request | Response and execution |
|---|---|
| Missing time or conflicting camera | Ask one actionable question. Preserve the photo and other resolved fields. |
| Yellow hoodie with a black backpack | Explain which clothing can be searched and that bag presence cannot be verified. Offer **Search supported details** and **Edit search**. |
| Photo plus jacket and walking direction | Retain the photo and supported attributes. List the omitted action. Require explicit acceptance of the reduced scope. |
| Vehicle, identity by name, prediction, unsupported negation or event-only question | Explain the limitation. Disable submission and allow editing. Never turn “not red” into “red”. |
| Requested region partly indexed | Show exact searchable intervals, gaps and coverage. Require review of the available portion. Zero usable coverage cannot execute. |

**Contract.** The reduced-search action requests a fresh review with the omitted clauses visible. Bind approval to the exact site, draft version, input, photo revision and dropped constraints. Reset it after edits. Validate the decision on the server. Disallow stale or fabricated confirmations and direct submission of unsupported plans. Keep location/time restrictions intact. Require the normal submit action after review.

**Exit.** Replay SEARCH-002/152 with and without photos, and the unsupported negatives in the matrix. Confirm no jobs or result rows on refusal, no silent text-only fallback and exactly one submission on a double click. **Recovery.** Disable the reduction action and retain explanation plus edit if consent cannot be validated.

#### R11f local verification

- EDIT-055 now separates supported appearance from bags and movement. A draft with usable details offers **Search supported details** and **Edit search**. Approval generates a separate indexed review showing omitted terms and searchable intervals. The operator still submits explicitly. A bag alone without clothing or a photo remains unsupported. Use Edit search to correct it. General conversation recovery for CONV-002 belongs to R11g.
- EDIT-056 blocks the audited negative appearance, vehicle, name, event, weapon and prediction prompts. Camera exclusions and targeted colour corrections remain available. Recognition uses bounded English patterns and does not guarantee detection of unfamiliar paraphrases.
- A one-use decision is bound to the site, plan UUID, original input, turns, interpretation, photo revision and omissions. The server locks the expiring draft, checks photo and map state, and rebuilds coverage. Changed scope and follow-ups require a new decision. Pending drafts cannot submit or be used as executable parents. No schema, worker or gallery migration.
- Replayed SEARCH-002 and SEARCH-152 on the isolated Sequence 1 site with and without an attached local test JPEG. Verified text and combined mode respectively, matching camera/time filters, rejection of direct submission, fabricated or replayed decisions and mismatched photos, and one request ID per pair of simultaneous submissions using the same key. These checks cover review and submission, not visual accuracy. A database check found 28 pending or consumed decision drafts with zero requests and zero associated work rows.
- Edge at 1280 and 390 CSS pixels passed edit, approval, partial coverage, gap navigation, unsupported negation and zero-index checks. Camera 4 remained scoped after approval and scope revision. A conflicting camera selection required clarification and the CONV-009 weapon follow-up was refused.

### R11g — Ordering and conversations

**Ranking.** Inspect `_quantity`, `_rank_slice`, `_rank_key`, `retrieve` and `app/search/archive_ranking.py`. The SQL can order by time before LIMIT, losing more relevant candidates. Recognize unnumbered earliest/latest and separate sort from count. Build a bounded relevance pool across segments and modalities before chronological ordering. Use the existing mixed retrieval depth as a starting point. Test a known irrelevant early frame, relevant later frame, ties, multiple segments, photo-only and mixed searches. Apply deterministic tie breaks and the final limit after filtering. Label bounded results “Earliest among matched candidates” and disclose truncation. Require evidence before advertising exhaustive earliest sightings.

**Counts.** Resolve tracklets and supported statistics aliases. Explain the unit and grouping window for “most crowded”. Clarify where no valid statistic exists. Distinguish tracklets from unique people. Implement per-camera grouping and duplicate policy only with a defined key and tests, otherwise give an explicit limitation. Verify Camera 2 counts against scoped database totals.

**Conversation.** Keep an editable conversation when no plan ID exists. Use the current draft and unresolved fields for pre-plan clarification, then the existing follow-up endpoint once a valid context exists. Preserve photo expiry and avoid persisting temporary evidence. Version requests, ignore late responses and prevent rapid double submissions. Restore the prior workspace on Back. Replace obsolete person banners when switching to statistics. Re-enable submission after a valid correction.

**Exit.** Replay all 20 conversations turn by turn, including blocked original turns. For CONV-003 verify photo Back, 004 time narrowing, 007 statistics and 001 the earliest-three refinement. Track scope, enabled actions and previous results at each turn. **Recovery.** Revert ranking and conversation changes independently. Keep explicit unsupported states for any disabled action.

#### R11g local verification

Implemented EDIT-057 and EDIT-058. See the [ordering and conversation replay](../reports/search_ordering_and_conversation_checks.md) for the ranking limits, count comparison, all 20 conversation outcomes and remaining validation boundaries. Local unit run passed 273 tests with three optional skips. The frontend build passed. Keep the provisional relevance cutoffs under review during labelled evaluation.

### R11h — Repeat the audit and prepare acceptance

Build a repeatable test matrix from the frozen audit before changing case expectations. Keep stable SEARCH, CONV and OBS IDs, fixture version, local clock, input mode and exact expected scope. Store sanitized expectations in tests. Keep raw media, logs, tokens and generated artifacts outside Git. Reserve at least 30 unseen English paraphrases covering time, cameras, exclusions, attributes, unsupported clauses and corrections. Record expected outcomes before running them.

| Check | Required evidence and proposed gate |
|---|---|
| Scope and integrity | Zero known silent camera/time expansion, inverted exclusions, wrong-site evidence, unapproved dropped clauses or new indexing jobs caused by Search. Compare submitted scope and every returned timestamp and camera. |
| Intent and clarification | Re-run 165 standalone cases and 20 conversations via browser. Check every expected clarification and supported intent in deterministic tests. Require every listed edit regression to pass. Report remaining partial/failed cases individually. |
| Retrieval | Repeat the original 62 submissions under equivalent conditions where still valid, plus newly executable cases. A deliberately blocked former submission must prove the corrected behavior. Require no unexplained 5xx, duplicate submissions or failed eligible retrievals. |
| Visual relevance | Repeat all 12 OBS examples, reporting rank, missed targets and before/after counts by scope. Review any regression before approval. Use held-out labels for formal accuracy in M17. |
| D-01 and latency | For upload and paused frames, photo-only and combined, run three cold and three warm attempts per combination on isolated workers (24 total). Measure detection, selection, planning, submit and retrieval. Distinguish startup 503, detector timeout and pending planning beyond 60 s. Report timings, sample sizes, median, worst and p95 only for sufficiently large groups. |
| Operator UI | Seven tabs at 1440, 1366 and 390 px, short desktop and actual 200% zoom. Exercise keyboard, touch, long names, blocked storage, failed refresh, offline recovery, expiry, Back and unsaved site switches. |
| Deployment | Verify isolated upgrade, rollback, site restrictions, same model fingerprints and unchanged source checksums. Record primary deployment separately. |

These are proposed release gates. A silent scope error can invalidate an investigation, so one confirmed instance blocks release. The audit includes deliberately unsupported inputs. A truthful refusal is a pass when appropriate. Keep the original verdict, new verdict, reason and reproduction evidence side by side. Report separate counts for planned, submitted and retrieved cases. Never count skipped checks as passes.

#### R11h local verification (`fcd2388` + uncommitted H2 closure)

Initial R11h pass committed at `fcd2388` with owner-verified actual 200% browser zoom (**H1** & **H3** complete). Corrective H2 pass strengthened `scripts/processing/search_prompt_regression.py` (`11` negative unit tests in `tests/unit/test_search_matrix.py`), added `26` fresh cases in `tests/fixtures/search_fresh_prompts.json`, gated unsupported accessories (`SEARCH-035`) & mixed negative-carry/group counts (`SEARCH-013, 029, 113`), resolved spelled camera numbers (`SEARCH-055`), improved colour/clothing vocabulary & contradiction checks (`SEARCH-043, 052, 115, 117, 160`, `UNSEEN-015, 019`), guided route/lock clarifications (`SEARCH-097, 101, 104, 109`), fixed `CONV-008` camera-filter sync & text-only transition and `CONV-019` `Update proposal` / live map-change detection, and fixed anaphoric references (`that area`, `same place`, `previous camera`, `there`). Corrective Edge replay achieved `162 PASS / 1 PARTIAL / 2 FAIL` standalone (51 direct + 1 paused + 15 approved reductions = 67 retrieved, `0` scope leaks), `19/20` conv (`CONV-008` & `CONV-019` PASS), `32/32` unseen, `26/26` fresh, `12 OBS` probes, isolated Map-ON/unavailable lifecycle, and `12/12` post-fix warm D-01 trials. See [search_and_operator_regression_report.md](../reports/search_and_operator_regression_report.md). **R11h (`H1`–`H3`) is complete** (uncommitted for owner review; next: `R9h` and `R10k`).

**Final H2 follow-up.** The [closure report](../reports/search_and_operator_regression_report.md) records watch and wristwatch consent, negated and conflicting photo commands, and request-ID checks. The repeat run confirmed 67 distinct retrieved cases, 19 successful photo conversation turns and 12 warm trials. Run the browser suites sequentially because a concurrent paused-frame retest timed out before passing independently.

## Execution and handoff

- **Local resources.** Use the existing Sequence 1 eight-camera preview, CPU worker, Edge/Playwright and isolated PostgreSQL/pgvector copy throughout R11. R11a–d need the registry and controlled fixtures. R11b and e–h also need real playback, indexed features and the relevant local workers. Capture host configuration, worker count, model, free disk and load before comparing timings. Keep the primary archive read-only during rehearsal.
- **Test entry points.** From the repository root run `npm --prefix web run build`, `python -m pytest tests/unit/test_prompt_planning.py` and `python -m pytest tests/unit` in the configured environments. Use disposable services for database tests including `tests/integration/test_site_classification.py` and `tests/integration/test_indexing_progress.py`. Extend the existing browser checks in `scripts/processing/workspace_navigation_browser.py` and `scripts/processing/setup_timing_browser.py`. Inspect each script's required arguments and fixture safeguards. Run targeted checks per stage and the complete suite on the candidate.
- **Evidence.** At each stage record commit, environment, exact commands, case IDs, expected versus actual outcomes and Pass/Fail/Pending. R11h reconciles every row against the operator edits. Resolve blockers, retest changed areas and issue a new candidate hash after fixes. Preserve the original audit for comparison.
- **Acceptance.** Run [R9h](operator_ui_revision_plan.md) and [R10k](operator_experience_revision_plan.md) against the same candidate. Record the independent uncoached operator trial and owner decision separately in **[LOCAL_RELEASE_ACCEPTANCE.md](../../../docs/architecture/LOCAL_RELEASE_ACCEPTANCE.md)** *(technical & automated gates **PASS** on `cac43ff` + `DEF-H4H5-01` fix; human operator trial §23 and owner review sign-off §24 **PENDING**)*. Include historical map revision switching, playback drift, cleanup/rebuild, recovery and rollback. After both local passes and resolution of release blockers, complete G1-G4 before starting M16 on `projectV3`.
- **Dataset.** No external drive is needed to begin. Follow the [SCOUT data plan](../../../docs/guides/scout_dataset_split.md) and [fine-tuning plan](../../../docs/guides/scout_clipreid_training_plan.md). Keep Sequence 1 held-out identities sealed and Sequence 2 reserved for the verified 22-camera showcase and system evaluation. Keep full-site sign-off pending the real dataset checks. Reserve independent evaluation for M17b after R19.
