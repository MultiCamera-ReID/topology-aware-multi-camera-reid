# R10 implementation plan — Operator experience and investigation workflows

**29 December 2026 · projectV2 · In progress.** The owner reviewed [EDIT-028 through EDIT-040](../../../docs/guides/EDIT.md#operator-review-before-m16) after R9g. This plan takes those changes through local acceptance before [M16](../../../docs/architecture/archive_platform_implementation_plan.md#m16--installation-access-and-recovery). R10a through R10j passed local verification (R10h `9781463`, R10i `cd6a0f9`). The collapsible desktop sidebar has viewport/regression passes and remains uncommitted pending actual 200% browser zoom via Chrome controls. Complete [R11](search_and_workflow_revision_plan.md) before R10k.

## Start here

R10a began on the eight-camera Sequence 1 development preview. First reproduce the conflicting saved-journey heading and overlapping coverage counts on the same build. Record the revision, worker state and indexed window. Preserve the existing working preview. Use an isolated copy for changes to data, schedules, maps or storage.

Implement R10a through R10j in order. Each row lists minimum dependencies if a change needs to be isolated. Apply accessibility and state preservation throughout. R10i and R10j consolidate and retest them. Run R10k and the pending [R9h checks](operator_ui_revision_plan.md#r9h--local-acceptance-before-m16) together on the final local build. Record both decisions before M16 starts.

| Stage | Scope | Edit IDs | Depends on |
|---|---|---|---|
| R10a | Saved review status and Coverage | EDIT-028, EDIT-029 | Reviewed R9g and fixes through EDIT-027 |
| R10b | Search and results | EDIT-030 | R10a |
| R10c | Select a person in playback | EDIT-031 | R10b |
| R10d | Reviewed journey workspace | EDIT-032 | R10a, R10b, R10c |
| R10e | Find and resume investigations | EDIT-033 | R10a, R10d |
| R10f | Synchronized camera wall | EDIT-034 | R10c |
| R10g | Camera map editing and activation | EDIT-035 | R10b, R10d |
| R10h | Setup and indexing feedback | EDIT-036 | R10a |
| R10i | Navigation and work preservation | EDIT-037, EDIT-038 | R10a–R10h |
| R10j | Storage, language and accessibility | EDIT-039, EDIT-040 | R10i |
| R10k | Acceptance, regression and handoff | All 13 | R10a–R10j and R11h |

## Delivery rules

- Keep the base encoder, existing index and map versions. A search may encode a temporary query. Searches, replays and exports must create zero archive indexing jobs. Separate background work from work caused by the test request.
- Use Sequence 1 cameras 0–7 and approved development photos. Keep held-out data sealed. Use labelled fixtures for 22 channels (0, 2, 5–24) and 25 tiles (0–24). Neither requires the external drive. Measure actual stream limits later on the verified archive.
- Prefer existing API contracts. Any schema change needs an additive migration, defaults for existing rows, site checks, a backup and a tested rollback on a copy. Keep new calls compatible with the previous UI during rollout. Never log query photos, descriptors or temporary references.
- For each stage capture a failing example before changing behaviour, add regression coverage, run affected tests and the production web build, then review desktop and phone views. Record commit, environment, commands, expected and observed results, skips and remaining risks. Commit each verified stage separately. If a test fails, fix and rerun before marking that stage passed.

## R10a — Correct status and coverage

**Work.** Trace History, result retrieval and saved review loading through `app/api/archive_review.py`, `web/archive.tsx` and `web/search-plan.tsx`. Separate request state, saved journey state and retrieval errors. Share a display-state resolver. Only show “Finding matches” for an active search. Opening a saved journey should load the reviewed route independently of candidate or clip availability. Keep retry specific to the failed operation.

In `web/archive-coverage.ts` and `web/coverage-view.tsx`, merge overlapping intervals within the selected range. Keep playback counts separate. With readable time, classify all, some or zero searchable seconds as fully searchable, partly searchable or waiting. Without readable time, distinguish unavailable recordings from no recording. Flag missing portions independently. Add clickable categories, an incomplete filter, clear filters and reasons linking to Setup. Reuse R10h estimates when available.

**Pass when**

- Delayed results, complete, partial, no matches, paused, cancelled, worker failure, expired evidence and missing clips all show the correct state. A saved route opens without a submission or a false running label.
- A fixed eight-camera example with three complete and five partial cameras reports eight playable and exactly eight classified. Verify missing, overlapping, unreadable and zero-length intervals separately. Filtering changes the list predictably.
- Camera 2 on 25 Dec 2026, 12:45–12:50 Asia/Kolkata opens the exact interval in a separate draft on the reviewed fixture. Live coverage may change. Preserve playback, zoom and the original draft.

### R10a local verification

On 28 December 2026 the production web build passed on the Sequence 1 preview. The browser checks below use the eight-camera site on port 5177. Run both scripts with the site ID via `--site` and the preview origin via `--url`.

- [Review status](../scripts/legacy_search_review_browser.py) opened a saved journey with the ranking response held, then simulated expired evidence, unavailable worker and retry, empty and partial results, failure, pause and cancellation. The browser observed zero search submissions.
- [Coverage](../../../scripts/processing/coverage_browser.py) passed at 1440 and 390 pixels. Browser fixtures reproduced three full and five partial cameras, missing, overlapping, zero-length and unavailable recordings, and paused and completed schedules. Camera 2 opened 25 Dec 2026, 12:45?12:50 Asia/Kolkata and returning restored the original draft. The browser checked time filters and interval navigation on the preview.
- Fixtures intercepted responses in the browser. Live worker interruption, full-site performance and the independent operator trial remain separate checks.

## R10b — Simplify search and results

**Work.** Update `web/search-plan.tsx`, `web/photo-picker.tsx` and `app/api/search_plans.py` where needed. Start with one description, Share image, date/time, optional location and Review search. Offer available dates and all searchable footage within server limits. Ask only for missing information. Summarize camera count, actual time range, map use, excluded intervals and indexed camera-seconds divided by requested camera-seconds. Keep warnings visible and technical details expandable. Require explicit confirmation after scope changes.

Show image, location, time, playback and Lock person in both grid and list. Explain ranking uncertainty under **Why this result?** Preserve automatic detection, manual selection, removal, retry and expiry.

**Pass when** text, image and combined searches work with matching preview and submitted scope. Exercise overnight dates, empty and partial coverage, conflicting filters, excessive scope, invalid image, worker retry and double-click submission. Empty coverage offers available times. One confirmation creates one search and no video jobs.

### R10b local verification

On 28 December 2026 the eight-camera Sequence 1 preview passed the production web build and the following local checks. Use the same site ID and preview origin as R10a. Both scripts are specific to this development archive, site timezone and indexed window.

- [Review and confirmation](../../../scripts/processing/search_scope_browser.py) passed in Edge at 1440 and 390 pixels. The check compares aggregated coverage, edits eight cameras down to seven, checks the revised plan ID and intercepts a double click with a simulated 503. It covers overnight and excessive windows, empty coverage with recovery, partial coverage with excluded times, unreadable photos and a prompt date conflicting with a selected date. One confirmation sent one submission attempt.
- [Live modes](../../../scripts/processing/search_input_modes.py) takes an additional `--clip` argument for a group frame from Sequence 1 Camera 0. Run on a development site where adding three History entries is acceptable. At 390 pixels, text, image and combined queries over 12:45?12:47 Asia/Kolkata on 25 Dec 2026 each returned 20 candidates. Each submitted the reviewed plan ID, cameras, time and map revision once. Each reported indexed-only processing with zero queued or leased video work. The test checked both layouts, the lock action and score explanation. This was a functional run. M17 measures accuracy.
- The backend shares the Coverage readiness query. Date suggestions span the site and depend on the required feature stages. The reviewed plan checks exact gaps, current sources, camera limits and scope before submission. A missing worker or invalidated segment still requires recovery through the existing review flow.
- The prompt planning, photo, ranking and replay unit suites passed 40 tests. Coverage navigation passed at 1440 and 390 pixels using a browser-only watch-only fixture so the filter remains testable after indexing finishes.

## R10c — Search from paused footage

**Work.** Connect the archive wall and recording dialog to the existing photo picker. Freeze the displayed source frame and presentation timestamp. Map selection boxes to original pixels across scaling, letterboxing and rotation. If playback cannot provide the frame, use a site-authorized still from that exact revision and time or explain why it is unavailable. Never silently substitute a nearby person or frame.

Offer **Find this person**, detection boxes, retry, manual crop and preview. Keep source camera/time separate from editable target cameras/time. Reuse R9 temporary selection limits, session binding and expiry. Release temporary data on replacement, cancellation or site change. Preserve the previous draft and paused position.

**Pass when** single, multiple, missed and unavailable detections, zoomed playback, expired selection and cancellation all have a usable outcome. Confirm selection opens review without submitting. Check that query bytes and tokens never enter persistent browser storage, URLs, logs or History.

### R10c local verification

The photo picker now uses thin, transparent outlines. Hover or keyboard focus opens an enlarged crop in a separate panel. On touch, tap a person or number to preview, then choose **Use this person**. The numbered controls help when detections overlap.

- [Browser walkthrough](../../../scripts/processing/playback_photo_handoff_browser.py) passed in Edge on the eight-camera preview. It used the expanded native camera at 1440 px and the converted recording dialog at 390 px. It verified multiple detections, a simulated single detection, worker retry, manual crop when no person was detected, an unavailable still and selection expiry using the browser clock.
- The source camera and time appeared independently of the reviewed scope. The reviewed image-only search included eight cameras and submitted zero requests. Cancel kept the same paused position and preserved the original Search draft. The selected photo was cleared on cancellation or expiry.
- The production build and 13 targeted unit tests passed. [Frame tests](../../../tests/unit/test_displayed_frame.py) verified the source timestamp and original dimensions when preview frames are dropped, and rejected off-tick timestamps and unavailable recordings. Browser tests covered the local footage and Edge. Other codecs and browsers remain part of release verification.

## R10d — Review and export a journey

**Work.** Reuse `web/journey-review.tsx`, `web/archive-journey-map.tsx`, `web/archive-journey-report.tsx` and `app/api/archive_journey.py`. Give a locked reference its own workspace. Synchronize the selected visit across the route, chronological list and player using visit IDs. Keep review next, accept, reject, undo and save close together. Guard change, unlock and navigation when edits are unsaved.

Distinguish recorded sightings, operator decisions, pending candidates, gaps and inferred paths. Provide one print/export action with a preview of the saved review, time zone, missing clips and excluded visits. Require saving or explicitly using the last saved version. With no map, retain the ordered visits.

**Pass when** a two-visit route with pending and rejected candidates reopens correctly. Revisit one camera, undo a decision and test missing footage. Verify export order, labels and exact reference/accepted visit set against the preview at both widths. No pending sighting appears as confirmed.

### R10d local verification

- The production build and four targeted unit tests passed. The [saved journey browser regression](../scripts/coverage_journey_handoff_browser.py) passed at 1440 and 390 px on the eight-camera preview. It reopened two saved visits on the same camera, checked synchronization between map, timeline and selected footage, downloaded PNG and PDF, and compared the export's ordered visit IDs with the saved decision set.
- The browser changed a decision, previewed the last saved version, tested undo and exercised **Save and preview** with an intercepted save response to preserve the original review. It simulated unavailable recordings and checked that the export retained the visits with a warning. The [review status regression](../scripts/legacy_search_review_browser.py) confirmed that saved journeys remained accessible with delayed or expired ranking results.
- Export checks current recording availability without decoding every clip. A source that passes that check can still have a playback error.

## R10e — Organize History

**Work.** Extend the paginated history query in `app/api/archive_review.py` and the list in `web/archive.tsx`. Apply site-scoped keyword, date, camera, input mode, status and saved-journey filters before pagination. Use stable ordering with an ID tie-breaker. Store optional display names and pins separately from original query and audit data. Until authenticated ownership exists, label shared site metadata explicitly and document the M16 permissions decision.

Group by local submission day. Show recording range separately, available result count, camera count, mode and outcome. Put jobs under Details. Remove broken separators. Provide View results and Open saved journey.

**Pass when** repeated descriptions, unnamed image searches, unknown counts, dates spanning midnight and multiple pages remain distinguishable. Renames and pins survive reload without changing evidence. Verify isolation, concurrent edits, migration rollback and restoration of filters, page and scroll position.

### R10e local verification

- [History browser regression](../../../scripts/processing/search_history_browser.py) passed at desktop and phone widths on the eight-camera development preview. It checked the second page, reopening results and a saved journey, filter restoration, image-only searches and the rename and pin controls. It intercepted metadata changes to preserve the preview records.
- [PostgreSQL regression](../../../tests/integration/test_investigation_history.py) exercised real metadata writes, stale versions, cross-site access, known and unknown result counts, duplicate descriptions, site-local date boundaries and filtering before pagination. Migration 0029 was upgraded, downgraded and upgraded again on a disposable database. Downgrading removes shared names and pins. Preserve them in the database backup if rolling back.
- Names and pins are shared by site. M16 must enforce and test which authenticated roles can read History and change this shared metadata. The migration preserves request IDs and stores no reference image or token.

## R10f — Improve the camera wall

**Work.** Update `web/camera-wall.tsx`, `web/src.tsx` and playback controls. Retain 1/4/8 tiles. Add 9/16/25 layouts with bounded decoder use, lighter previews and paging fallback. Group date, clock, gap markers, speed, restart and Pause playback. Add wall fullscreen, camera/location overlays, keyboard and double-click expansion, per-tile buffering and compact quality settings. Clearly label recorded footage.

**Pass when** eight real cameras remain synchronized after seeks, speed changes, fullscreen, paging and late starts. Compare drift, CPU, memory, dropped frames and recovery against the same baseline playback run. Verify camera selection on both fixtures, off-screen suspension and the R10c frame action after resizing. Record supported layouts and any fallback. Reserve full-stream claims for real footage.

### R10f local verification

- **Supported layouts & fallback:** Retained `1`, `4`, and `8` tiles; added `9` (3×3), `16` (4×4), and `25` (5×5) layouts with paging (`Previous cameras` / `Next cameras`). Live `<video>` decoding is bounded to **`8` decoders max** per visible page; tiles beyond `8` render lighter server-side JPEG poster previews (`Light preview` badge) that expand to full video on click/double-click/`Enter`. Full-stream claims remain reserved for real footage.
- **Controls & interactions:** Grouped `RECORDED FOOTAGE` badge, date, shared clock (`tabular-nums`), time zone, `Pause all` / `Play all` (noting indexing continues), `Restart`, playback speed (`0.5×`, `1×`, `1.5×`, `2×`), wall `Fullscreen`, collapsible `Quality` settings, proportional timeline gap strip, subtle camera/location overlays, double-click and keyboard `Enter`/`Space` expand (`Escape` returns to grid), and `IntersectionObserver` off-screen video suspension.
- **Baseline vs R10f (8 real cameras, headless Edge `1440 × 900`, 5 s play + seek to 120 s):**
  - Baseline: `8/8` playing, `max_drift_s: 0.033 s`, `dropped: 166/1,310` (`12.7%`), JS heap `6.90 MB`, `TaskDuration: 2,091 ms`, post-seek pause `max_drift_s: 2.8 s`.
  - R10f: `6/8` playing + `2/8` below-fold tiles automatically suspended by `IntersectionObserver`, `max_drift_s: 0.1 s`, `dropped: 433/4,179` (`10.4%`), JS heap `6.98 MB`, `TaskDuration: 4,096 ms`, post-seek pause `max_drift_s: 2.8 s`.
- **Verification:** `npm --prefix web run build` passed. `verify_r10f.py` passed with zero console/page errors across real 8-cam (`1440 × 900` & `390 × 844`), `playbackRate = 2`, double-click + `Escape`, keyboard `Enter` expand, `Find this person` after resize (`1440 × 900` -> `1024 × 768`), 22-channel fixture (`[0, 2, 5–24]`, layouts `9`/`16`, page 3 = `4` tiles, late-start gap detected), and 25-channel fixture (`[0–24]`, `8` live decoders + `17` light previews, zero overflow). Existing [camera_wall_layout_browser.py](../../../scripts/processing/camera_wall_layout_browser.py) passed.
- **Carried to R10k:** **D-01** (intermittent search planning hang after photo selection) remains in the R10k checklist below.

## R10g — Make map activation explicit

**Work.** Group `web/map-editor.tsx`, generation, updates and versions into Build map, Suggestions and Versions. Guide first placement and connection. Support node dragging, two-camera selection, keyboard/list editing and automatic layout preview with undo. Explain travel direction, realistic times and overlap. Preserve visible arrows, trackpad zoom and diagram space. Hide diagram-only tools in list view.

Show draft, published revision and **Use this map for search** independently. Explain unavailable activation. Show scope and cost before one-time or continuing suggestions. Require review before changing the draft and explicit publication before changing the searchable map.

**Pass when** empty and dense fixtures work by mouse and keyboard. Preview/undo layout, reject suggestions, save without publishing, publish with search off, enable use and restore a version. Verify the actual revision used by new requests and prove old reviews retain their original context.

### R10g local verification

- **Changes (`web/topology-map.tsx`, `web/topology-map.css`):** Grouped map controls into **Build map**, **Suggestions** and **Versions**. Added the three-step **Set up your camera map** onboarding card for unconfigured sites, two-camera connection selection (`Connect two cameras`, mouse and keyboard), helper text explaining one-way travel bounds vs simultaneous overlapping views, deterministic BFS `Auto-arrange` layout with preview (`Apply layout` / `Cancel preview`) and undo, duplicate-suggestion feedback, explicit message when the selected revision is already active for search, and `<main className="site-map">` landmark (**D-09** for `/topology`). Diagram-only tools (`Fit map to view`, `Focus neighbours`, `Auto-arrange`) now hide in **List view** (**D-04**). Horizontal layer spacing in `autoArrangeLayout` scales dynamically within the `1440 px` canvas width to prevent node crowding on deep graphs.
- **Automated & browser checks:**
  - `npm --prefix web run build` passed (`tsc && vite build`, zero errors) and `personreid-local-web-1` rebuilt healthy on `http://127.0.0.1:5177`.
  - Targeted unit tests (`test_map_revisions.py`, `test_topology_config.py`, `test_archive_map_suggestions.py`): **11 passed**.
  - Existing [map_suggestions_browser.py](../../../scripts/processing/map_suggestions_browser.py) against `http://127.0.0.1:5177` and isolated API `http://127.0.0.1:8052`: **passed** (toolbar, version history, zoom persistence, manual link protection, generation preview/cancel, accept/reject/restore suggestions, pause automatic updates, revision restore, and `390 × 844` mobile sheet).
  - Focused R10g browser verification (`primary_readonly`, `disposable_workflow`, `dense_16_fixture`) passed with zero console or page errors:
    - Primary site (`1c239d67-8175-4d63-a8c0-9b4db5de2f4a`, read-only): verified `<main>` landmark, grouped toolbars, **Search map off**, **List view** hiding diagram-only tools (**D-04**), and zero horizontal overflow at `1440 × 900` and `390 × 844`. Primary topology remained untouched (`revision: 0`, `search: {revision: null, version: 0, available: true}`).
    - Disposable site (`8052`): walked from empty onboarding card (`0 of 3 placed`) through camera placement, keyboard arrow-key movement, two-camera keyboard connect with `Directed transition`/`Overlapping views` helper text and travel bounds, `Auto-arrange` preview/cancel/apply/undo, save draft without publishing (`revision: 0`, search `null`), publish rev 1 with search off, enable rev 1 (with already-active message), publish rev 2 while keeping search pinned to rev 1, restore rev 1 into draft, and reject a simulated suggestion without changing the draft.
    - Dense 16-camera fixture (`8052`): `Auto-arrange` placed all 16 cameras inside `[0..1440] × [0..970]` with strict non-overlapping bounding boxes (`>= 148 px` horizontal or `>= 56 px` vertical separation), visible arrowheads, and diagram-only tools hidden in **List view**.
- **Search revision & historical context contract:** Verified by code inspection in `app/storage/map_search.py`, `app/api/archive_search.py`, and `app/api/archive_journey.py`. `submit_search` enforces exact `topology_revision` and `map_search_version` matching (HTTP `409` if changed after review), and `_original` / `evaluate_journey` load the immutable historical `topology_revision` saved with `archive_processing_plans`. Live end-to-end indexed search execution across a map revision switch was **not executed** here because the isolated API (`8052`) has no indexed worker and the primary site map was kept unchanged; carry that live run into R10k.
- **Pre-R10h follow-up.** Production build passed. Edge with an older saved draft and an editor matching the published map (intercepted responses) showed No draft changes. Applying Auto-arrange showed unsaved changes and Undo cleared them. Revision selection and activation were 10 px apart at 1366 px and wrapped at 390 px. History and Storage landmarks remain assigned to R10j.
- **R10k live check.** On an isolated indexed site, save a review under revision A, switch search to B, verify the stale plan returns 409 and a newly planned search uses B. Reopen the original review and verify it retains A. Repeat the camera wall seek with all eight paused at 120 seconds, recording settling time separately from drift. The local repeat was still seeking at 3.5 seconds and aligned by 8.5 seconds.

## R10h — Explain indexing progress

**Work.** Use `web/registry.tsx`, `web/indexing-panel.tsx`, `app/api/indexing.py` and the shared header. Keep folders, progress, filterable cameras, bulk actions and advanced settings compact. Add an active-camera filter, explicit indexing switches and a separate reset impact preview. Link the site-wide indicator to Setup. Share a site-scoped refresh source and discard late responses after site changes.

Show coverage, active camera, segment, stage, elapsed time, completed steps and last successful refresh. Retain per-camera tracking, photo and text durations. Distinguish sample totals, time per video minute, footage remaining and estimated wall time. Derive estimates only from comparable completed work and an active schedule. Explain sample selection and suppress estimates on stale or insufficient data. Distinguish idle, no schedule, paused, queued, storage blocked, offline and unreachable status.

**Pass when** an already open panel advances through all stages and segment completion without reload. Test controlled poll responses and one real transition. A timer alone never changes searchable coverage. Check all tabs, camera pause/resume, worker loss and recovery, stale requests, filters and reset cancellation. Indexing controls leave playback intact.

### R10h local verification

- The site indicator opens **Setup > Background indexing**. Header, Setup and Coverage use the same site snapshot. The three reads refresh together five seconds after the last poll finishes. Failure keeps the last good coverage, marks it stale, stops the live clock and hides estimates. A site change discards the previous feed.
- **Searchable** is the proportion of eligible recording time covered by all three current features. The live segment clock and completed-step counter are separate. Active means in progress. Switches control future indexing. **Preview index reset** opens the existing camera-specific Storage review and requires separate confirmation.
- **Estimate** uses elapsed processing seconds divided by footage seconds for each stage, summed and multiplied by remaining camera-seconds. Each stage needs 3 to 12 matching completions within 24 hours. A single recent worker, current work and active schedules covering the archive for every pending camera are required. This is approximate because of partial segments, environment and scene variation. A missing estimate does not stop processing.
- **Read-only browser checks.** Run `scripts/processing/setup_timing_browser.py --site <eight-camera-site>` against the local preview. Edge at 1440 and 390 px kept step details open across controlled tracking, photo and text updates without changing coverage on a timer. Desktop checks include worker loss, failed refresh and recovery. The read-only `check_progress` fixture from `indexing_recovery_browser.py` exercised 22-channel paging, selection, folder loss, disk pressure and failure states.
- **Isolated QA.** Edge checked the indicator across all seven tabs, filtering, camera pause/resume, reset preview cancellation and return via the header. Playback held its paused time and resumed. A site change with an outstanding status request used the destination site's link. The production web build and PostgreSQL coverage fixture passed. The estimate appeared with three samples per stage and disappeared with two. A processor loss stopped elapsed feedback, and retry restored the active job after a failed status request. The eight-camera preview is local evidence. Full-scale throughput remains a separate dataset check.

- **Real completion.** A separate PostgreSQL copy and API leased a five-minute Camera 7 segment for the final text stage. The local archive worker encoded 503 existing crops and submitted them through the normal endpoint. In the open browser, searchable camera-seconds stayed at 9,268 during the elapsed-time check and advanced to 9,568 after publication. The live job disappeared without a reload. This exercised a final-stage rerun on an existing segment, not a full reindex of the original archive.

## R10i — Keep navigation and work predictable

**Work.** Extend `web/src.tsx` and `web/workspace-active.ts`. Provide a labelled narrow-screen menu, visible current destination and authorized site picker. Classify test sites explicitly, retain data and keep authorization checks server-side. Confirm site changes with unsaved work. Isolate drafts by site and session. Reserve authenticated account enforcement for M16.

Preserve ordinary detours, Back/Forward, selected times, valid references, result position, map viewport, filters and unsaved decisions. Give incoming Coverage, playback and History links separate context and a return path. Refresh data in place. Explain which temporary inputs require reattachment after hard reload.

**Pass when** all seven tabs are discoverable at 390 px without a hidden swipe. Start a draft, open a saved journey, visit Setup, open a Coverage interval and return. Verify scope, focus, position and paused playback. Test rapid site switches, deep links, failed refreshes and expiry. No cross-site evidence, stale response or duplicate submission is acceptable.

### R10i local verification

- **Changes:**
  - **Backend site classification & server-side access:** Additive migration [0030_archive_site_classification.py](../../../alembic/versions/0030_archive_site_classification.py) adds `archive_sites.site_kind` (`standard` / `demo` / `qa`, default `standard` for all existing rows). [registry.py](../../../app/api/registry.py) enforces server-side visibility via `ARCHIVE_ALLOW_TEST_SITES` (default off / operator mode, never inferred from site names or client headers) and emits `X-Site-Access-Mode: operator|admin` on `GET /v2/sites`. [main.py](../../../app/api/main.py) installs `enforce_site_access` across all `/v2/sites/{site}/...` routes so direct URLs and sub-route API calls to `demo`/`qa` sites return HTTP `403` in operator mode. Installers explicitly classify existing sites before operator use with [classify_site.py](../../../scripts/data/classify_site.py) against an admin-enabled API (`ARCHIVE_ALLOW_TEST_SITES=1`): `python scripts/data/classify_site.py --api <admin-url> --site <site-uuid> --kind demo|qa|standard`. Full accounts, per-user RBAC and protection of worker/legacy `/v1/runs/*` routes remain in M16.
  - **Navigation, site picker & work preservation:** [workspace-active.ts](../../../web/workspace-active.ts) adds `UnsavedWorkContext`, `useUnsavedWork`, and `clearTemporarySiteState`. [archive.tsx](../../../web/archive.tsx) and [archive.css](../../../web/archive.css) replace the clipped `390 px` horizontal strip (`370 px` visible / `713 px` total before) with a labelled **Menu** drawer showing all seven destinations (`44 px` touch targets, arrow-key/Home/End navigation, `Escape` dismissal, focus restoration), add a searchable site picker (`Find site…` stacked under full-width `Active site` on narrow screens) with explicit `Demo site` / `QA site` badges, render a dedicated **Site unavailable or restricted** screen when a requested `?site=` URL is unavailable or unauthorized (never opening a fallback site or applying incoming request parameters), replace the false-positive `onChangeCapture` flag with the real `UnsavedWorkContext` registry, add `AbortController` to `Load<T>`, add `origin` return paths (**Return to Coverage**, **Return to History**, etc.) while keeping original Search drafts separate, fix the `Search` tab fallback to prefer `/investigate?`, and pass hard-reload status into `SearchPlan`.
  - **Component wiring:** [search-plan.tsx](../../../web/search-plan.tsx) renders the origin return banner and hard-reload photo-reattachment notice, wires `Search draft` and `Journey review decisions` dirty tracking, and cancels stale `/v2/sites` reads. [topology-map.tsx](../../../web/topology-map.tsx) wires `Camera map edits` dirty tracking and explicitly saves/restores `viewport` scroll across tab switches. [storage-panel.tsx](../../../web/storage-panel.tsx) wires `Retention settings`. [registry.tsx](../../../web/registry.tsx) adds optional site classification in `SiteForm` when `allowTestSites` is enabled by the server. [workspace_navigation_browser.py](../../../scripts/processing/workspace_navigation_browser.py) opens the narrow-screen **Menu** button when visible at `390 px`.
- **Verification:**
  - `npm --prefix web run build` passed (`tsc && vite build`); `personreid-local-web-1` rebuilt healthy on `http://127.0.0.1:5177`.
  - `pytest tests/unit -q`: **179 passed, 3 skipped** (including 8 new tests in [test_site_access.py](../../../tests/unit/test_site_access.py)).
  - Disposable PostgreSQL migration & API test (`r10i_test_db` on `127.0.0.1:55512`, dropped afterwards): migrated `0029 -> 0030` (legacy site defaulted to `standard`, CHECK constraint rejected invalid value), downgraded `0030 -> 0029` (column dropped, row preserved), re-upgraded to `0030`, and passed [test_site_classification.py](../../../tests/integration/test_site_classification.py) (operator list filtering, HTTP `403` across `/v2/sites/{id}`, `/archive`, `/topology`, `/investigations`, `/indexing-schedules/workspace`, `/cache`, name-independence, and operator create/reclassify `403`).
  - Disposable migrated full-stack run (`r10i_migrated_qa` + uvicorn on `127.0.0.1:8055` + new frontend on `127.0.0.1:5177` with `/v2/**` routed to `8055`, cleaned up afterwards): seeded `0029` with misleadingly named `"QA-looking Ordinary Site"` and `"Building Demo Annex"`, upgraded to `0030` (both `standard`), classified `"Building Demo Annex"` as `demo` via `classify_site.py`, then restarted in operator mode (`ARCHIVE_ALLOW_TEST_SITES=0`). Verified operator list hid `demo`, direct API calls returned `403`, `/investigate?site=<demo>&request=<id>` rendered **Site unavailable or restricted** without falling back to the ordinary site, and selecting the authorized site navigated cleanly to `/?site=<ordinary>` with no leftover query parameters.
  - Browser checks in Edge (`1440 × 900`, `390 × 844` with touch, `720 × 450` simulated 200% zoom, zero console/page errors):
    - `verify_r10i.py` (9/9 PASS): 7-tab `390 px` drawer (touch, arrows, Home/End, Escape, focus restore, indexing indicator -> Setup), zero false-positive unsaved dialog on camera filter, Coverage interval & History return paths with untouched Search draft, hard-reload privacy notice, map viewport scroll preservation, `720 × 450` zero overflow, searchable site picker with Demo badge & cancel/confirm unsaved warning, and failed refresh retry/recovery (`Status unreachable. Retrying` -> `100% searchable Idle`).
    - `verify_r10i_extra.py` (3/3 PASS): rapid site switch ignores delayed Site A response, unsaved map edits survive tab switch and report `Camera map edits` on refresh warning, double-click guard sends one `POST /search-plans` and preserves prompt on `503`.
    - `verify_r10i_journey_switch.py` (2/2 PASS): directly clicked **Accept sighting** on an existing saved journey (read-only, never saved), verified site-switch prompt named `Journey review decisions`, Cancel preserved the enabled **Save reviewed journey** button and active site, and Confirm cleared `personreid-locked:<site>:*` from `sessionStorage` with no leaked evidence on the destination site.
    - Existing regressions: [workspace_navigation_browser.py](../../../scripts/processing/workspace_navigation_browser.py) passed at `1440 px` and `390 px`; [setup_timing_browser.py](../../../scripts/processing/setup_timing_browser.py) (R10h) passed at `1440 px` and `390 px`; [playback_photo_handoff_browser.py](../../../scripts/processing/playback_photo_handoff_browser.py) passed (paused playback, `Find this person`, expiry, cancel, draft).
- **Environment note:** The primary preview backend (`personreid-local-backend-1`) was kept intact on its existing schema; the frontend handles older backends lacking `site_kind` and `X-Site-Access-Mode` safely (`standard` / `operator`). Internal worker routes (`/v2/processing/*`, `/v2/archive-work/*`, `/v2/archive-setup/worker/*`) and legacy `/v1/runs/*` endpoints remain deferred to M16 authentication. **D-01** remains in the R10k regression checklist.

## R10j — Clarify storage and standardize feedback

**Work.** Update `web/storage-panel.tsx` and shared UI helpers. Show Search storage limit, Server storage, How long to keep search data and Clean up search data. Separate site allowance from free disk above reserve. Identify the limiting resource. Visualize measured features and thumbnails, distinguish shared database totals and qualify forecasts. Preview affected dates, cameras, lost coverage, saved evidence impact and estimated reclaimed space. Revalidate stale confirmations and protect source video.

Use site-local human-readable dates with seconds when relevant, accessible filter removal, consistent status wording, plurals, keyboard focus, contrast, touch targets and text alongside colour. Keep actionable warnings visible. Announce meaningful transitions without reading timer ticks.

**Pass when** normal, low-space, unknown and stale preview cases behave correctly. Cancellation makes no changes. On a disposable copy verify cleanup impact, source checksums and restoration. Check seven tabs with keyboard, screen-reader labels, long names, 200% zoom, empty states and offline/retry flows.

### R10j local verification

- **Changes:**
  - **Storage (`EDIT-039`):** Reorganized [storage-panel.tsx](../../../web/storage-panel.tsx) and [storage-panel.css](../../../web/storage-panel.css) around four clearly labelled areas: **Search storage limit**, **Server storage**, **How long to keep search data**, and **Clean up search data**. Separated site allowance used/remaining from server disk free **above reserve** and shared PostgreSQL totals, added a limiting-resource pill with concrete action guidance, added a stacked visual bar distinguishing measured **Search features** from **Thumbnails**, flagged `unmeasured_crops` as a lower bound, kept pending/failed removal warnings visible when details are collapsed, qualified growth forecasts for short demo archives, and wrapped the view in `<main className="archive-ops">` (**D-09**). Enriched cleanup reviews with lost coverage, estimated space reclaimed, affected cameras (sample), explicit original-recording protection, no-undo notice, `aria-live="polite"` transition announcements, and double-submit ref guards on `cleanup` and `applyReset`.
  - **Shared formatting & accessibility (`EDIT-040`):** Added [ui-format.ts](../../../web/ui-format.ts) (`formatSiteDateTime`, `formatLocalInputDisplay`, `pluralCount`, `describeStorageLimit`) with unit tests in [ui-format.test.ts](../../../web/ui-format.test.ts). Applied site-local readable timestamps with seconds (e.g., `25 Dec 2026, 12:43:03 PM IST`) across [storage-panel.tsx](../../../web/storage-panel.tsx), [archive.tsx](../../../web/archive.tsx) (History, also wrapped in `<main className="history-page">`), [search-plan.tsx](../../../web/search-plan.tsx) (scope chips), [journey-review.tsx](../../../web/journey-review.tsx), and [indexing-panel.tsx](../../../web/indexing-panel.tsx). Added specific accessible names on removable Search filter chips (`Remove camera filter: …`, `Remove time filter: …`, `Remove location filter: …`). Updated [workspace_navigation_browser.py](../../../scripts/processing/workspace_navigation_browser.py) for the renamed `How long to keep search data` disclosure and to scroll the first video into view at `390 px` (R10f's `IntersectionObserver` suspends off-screen tile 0 below the taller stacked site picker).
- **Verification:**
  - `npm --prefix web run build` passed (`tsc && vite build`); `personreid-local-web-1` rebuilt healthy on `http://127.0.0.1:5177`.
  - `node --test web/ui-format.test.ts`: **4 passed**.
  - `pytest tests/unit -q`: **179 passed, 3 skipped**.
  - **Browser checks (Edge, zero console/page errors):**
    - `verify_r10j.py` (**4/4 PASS**): verified all four Storage areas, `<main>` landmarks on `/storage`, `/history`, and `/topology`, stacked breakdown bar, rich cleanup preview and Cancel (no mutation), `1440 px` / `390 px` / `720 × 450` (200% zoom) zero overflow, readable site-local dates across Storage/History/Journey, specific removable filter labels in Search, all 7 tabs, and **simulated** normal, low-disk, exhausted site allowance, unmeasured crops, missing free disk, failed refresh/retry, and expired/stale cleanup preview states.
    - Regressions: [workspace_navigation_browser.py](../../../scripts/processing/workspace_navigation_browser.py) passed at `1440 px` and `390 px`; [setup_timing_browser.py](../../../scripts/processing/setup_timing_browser.py) (R10h) passed at `1440 px` and `390 px`.
  - **Real disposable DB cleanup, full worker rebuild & search:**
    - `verify_r10j_disposable_cleanup.py` (cloned `r8c_testing` → `r10j_cleanup_qa` on `127.0.0.1:55512`, dropped afterwards): verified stale cleanup preview rejected (`409`), missing `review_key` rejected (`422`), cross-camera confirm rejected (`409`), confirmed clear matched preview (`12/12` work items, `853,684` estimated bytes, `0.0 s` searchable, other cameras unchanged), duplicate confirm rejected (`409`), and source MP4 checksums intact.
    - `verify_r10j_full_rebuild.py` (cloned `r8c_testing` → `r10j_rebuild_qa`, isolated `r8c-isolated-backend` container on `127.0.0.1:8057`, copied `archive/r8b-qa-42fd5b51/one/cam_0` mounted `:ro`, isolated `ARCHIVE_MEDIA_ROOT`, and dedicated `.venv-worker` process polling only `8057`; cleaned up afterwards): cleared `cam_0` (`48.0 s` → `0.0 s`), confirmed rebuild, rebuilt **all `48.0 / 48.0 s`** searchable in `179.0 s` (`0.0 → 12.0 → 24.0 → 36.0 → 48.0 s`), confirmed all other cameras unchanged, ran a real indexed-only search (`POST /search-plans` + `POST /search-plans/{plan}/submit` → `202`) returning **`20` hits on rebuilt `cam_0`** (`status: partial_results`, `12/12` complete, `0` queued, `0` leased, `0` failed), and verified all **`4` copied source MP4 SHA-256 checksums byte-identical**.
- **Zoom & sidebar status:** Layout at `720 × 450` CSS px (200% zoom viewport simulation) passed with zero horizontal overflow; **actual 200% browser zoom via Chrome controls is Pending** because Chrome remote debugging (`DevToolsActivePort`) was unavailable to the browser subagent. Collapsible desktop sidebar map-edit/pan/zoom/Undo regression ([sidebar_map_browser.py](../../../scripts/processing/sidebar_map_browser.py)) passed and remains uncommitted pending the manual 200% zoom check.
- **Remaining limitations:** Full-dataset claims remain pending until Sequence 2 arrives. **D-01** remains in the R10k regression checklist.

## R10k — Local acceptance and M16 handoff

Use the candidate verified in [R11h](search_and_workflow_revision_plan.md#r11h--repeat-the-audit-and-prepare-acceptance) for both R9h and R10k. Keep separate decisions for each trial.

Create `docs/architecture/LOCAL_RELEASE_ACCEPTANCE.md` during execution — see **[LOCAL_RELEASE_ACCEPTANCE.md](../../../docs/architecture/LOCAL_RELEASE_ACCEPTANCE.md)** (`Technical & Automated Browser Gates: PASS` on `cac43ff` + `DEF-H4H5-01` fix; `Independent Uncoached Operator Trial §23 & Owner Review Sign-Off §24: PENDING`). Link it here and from the R9 plan. Use one candidate revision for both decisions. Mark each row **Pass**, **Fail** or **Pending** with evidence. Record skipped checks as pending. Repeat affected tests when fixes change the candidate.

| Check | Required evidence |
|---|---|
| Build and regression | From the repository root run `npm --prefix web run build` and `python -m pytest tests/unit` in the configured environment. Run integration tests on isolated services. Extend the existing coverage, setup timing, R8 and R9 browser checks under `scripts/processing`. Record commands and failures. Re-verify **D-01** from [independent_browser_qa.md](../reports/independent_browser_qa.md): repeated photo-only and combined searches (upload + paused footage) with cold and warm workers. Require Ready and record separate timings for detection, selection, planning and retrieval. Flag a pending POST to `/v2/sites/{site}/search-plans` beyond 60 seconds after successful selection. Separately check for a 30-second HTTP 503 on `/search-photo/detect` under memory pressure. Capture the failing endpoint and worker logs without photos or tokens. |
| Workflow | Exercise seven tabs at 1440 × 900 and 390 × 844. Repeat the review at 1366 × 768. Record navigation, focus, loading, failure recovery and separate 22/25-channel layout results. |
| Timing | Repeat [R7e](scout_showcase_rehearsal.md) with map off and pinned. Record cold starts and at least 30 warm runs per input mode per map setting. Report median and p95 to first visible result, photo selection separately, indexed scope, input size and worker load. Compare text to [R8h-local](operator_rehearsal.md). Investigate misses against the proposed five-second warm target. Keep accuracy evaluation in M17. |
| Integrity | Compare source checksums and retained IDs, versions, settings and review decisions. Verify zero cross-site leaks and zero search-created archive jobs. Rehearse upgrade, recovery and rollback on a populated copy. |
| Independent operator | On a disposable installation observe an unfamiliar user without coaching. Connect a folder, explain partial coverage, locate an active stage, pause one camera, select someone from playback, run all three modes, verify the active map, reopen and export a reviewed journey, preview and cancel cleanup. Record elapsed time, wrong turns, requests for help and outcome per task. Fix blocked tasks and repeat with a fresh operator. |
| Owner review | Provide the candidate link, changes by edit ID, known limits and evidence. Record the owner's decision on revised workflows separately from the independent trial. |

**Start M16 only after** R10a–R10j and R11a–R11h are verified, critical tasks pass unaided, integrity and rollback checks pass, blocking defects are resolved and both R9h and R10k have recorded local passes. An automated walkthrough cannot substitute for the independent trial.

**Carry into M16** role checks for shared names, pins, site visibility and destructive actions, session invalidation at sign-out, offline workers and restore without temporary query data. Once the drive arrives, inventory real Sequence 2 channels, repeat the wall, indexing, search, map, export and recovery checks under load, and document actual capacity. Full R7, R8h-full and R9/R10 full-site verification remain required before M16 release sign-off. M17 remains last.
