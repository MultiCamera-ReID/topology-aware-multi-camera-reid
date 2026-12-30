# R9 implementation plan — First-time use and image search

**In progress · 28 December 2026 · projectV2**
[Requirements for EDIT-020 through EDIT-024](../../../docs/guides/EDIT.md#first-time-use-and-image-search) · [Project roadmap](../../../docs/architecture/archive_platform_implementation_plan.md)

An operator should be able to connect a recording folder, see which footage is searchable, find someone from a photo or description, review the actual clips and reopen a saved investigation. The first screen of each task should answer what is happening and what to do next.

**Start after R8h-local.** Keep its eight-camera timings, browser checks and first-time operator findings as the baseline. Use the existing Sequence 1 development clips, approved query photos and a separate simulated 22-channel interface fixture. Keep held-out identities out of development. No external drive, Sequence 2 download or model training is needed for R9a–R9h.

**Finish before M16 development.** All eight stages below require recorded local acceptance. The real 22-camera check is part of M16 release verification. M17 remains last.

## Delivery order

R9a through R9g passed local implementation checks. The owner reviewed EDIT-028 through EDIT-040. Implement [R10a–R10j](operator_experience_revision_plan.md) before running R9h alongside R10k. Record both decisions on the same revised build before M16.

| Stage | Deliverable | Requirements | Depends on |
|---|---|---|---|
| R9a | Temporary photo input and V2 search contract | 020 | R8h-local |
| R9b | Indexed image and combined retrieval | 020 | R9a |
| R9c | Share image, results and History replay | 020, 024 | R9b |
| R9d | Simple folder connection and indexing status | 021, 024 | R8h-local |
| R9e | Camera map toolbar and review panels | 022, 024 | R8e–R8f and R9d shared styling |
| R9f | Storage status and safe management | 023, 024 | R8d and R9d indexing states |
| R9g | Consistent navigation, coverage, results and journeys | 024 | R9c–R9f |
| R9h | Operator rehearsal and regression report | 020–024 | R9a–R9g |

## R9a — Define temporary image input

Update the [V2 planner](../../../app/api/search_plans.py), refinement and submission checks. Audit every use of a required or non-null original prompt, including History and follow-ups. Preserve existing text requests and coverage questions. Represent person searches explicitly as text, image or combined. Store the resolved time, camera scope, feature versions and optional map revision with the reviewed plan.

Use one photo and one selected person per search initially. Reuse appropriate validation and crop interactions from the [legacy picker](../../../web/image-query.tsx). Keep V2 independent of V1 run IDs. Begin with JPEG, PNG and WebP, at most 8 MiB and 16 megapixels. Check actual decoding, dimensions and orientation server-side, enforce bounds before expensive processing and discard embedded metadata.

Keep the original in browser memory. Process detection and the selected crop locally. Return a short-lived opaque reference bound to the site and session. Proposed initial expiry is 15 minutes of inactivity with a hard limit of one hour. Bound memory and queue size. Clear temporary bytes and descriptors on replacement, removal, cancellation, expiry and site change. Clear server references on restart. Keep them out of persistent drafts, logs, URLs, backups and History. M16 adds authenticated ownership and sign-out checks.

**Acceptance**

- Exercise valid inputs, whitespace, dates alone, an invalid crop, a corrupt file, a misleading extension and both size limits. Reject invalid requests without creating work or persistent media.
- Reject a reference from another site or session. Simulate expiry, cancellation, worker timeout and restart. Reattach without losing dates or text.
- Rehearse additive migrations and rollback on a database copy. Compare pre-existing plan, request, map and journey IDs and replay a historical text search.

### R9a local acceptance · 28 December 2026

**Passed for planning.** The [browser client](../../../web/search-photo.ts) sends the file to the [local API](../../../app/api/search_photos.py) for detection and selection. Under `/v2/sites/{site}/search-photo`, POST to `/detect` for oriented boxes, PUT to the base path with `X-Photo-Crop` set to `full` or left,top,right,bottom, and POST to `/clear` for removal. Use a fresh random `X-Photo-Session` and include the returned `X-Photo-Reference` on subsequent planning, review, replacement and removal requests. Only a non-secret revision and input mode accompany normal plan data in the database.

The single API process retains up to 32 selections within 64 MiB of RGB pixels. Two uploads can be active at once. References expire after 15 minutes idle or one hour total. The upgraded archive text worker handles detection. Authenticated ownership remains part of M16. R9a blocked image submission until R9b added ranking. The operator-facing picker belongs to R9c.

- [Photo tests](../../../tests/unit/test_search_photos.py) covered validation, scope, expiry and worker cleanup. The full unit run passed 147 tests with three optional dependency or weight skips. The production web build passed.
- A Sequence 1 camera 0 frame returned ten candidate boxes. Selecting one without dates requested a time window. Dates alone with that selection produced an image plan. Adding a red jacket produced a combined plan. Scope editing preserved image mode. Edge exercised the client directly through detection, selection, replacement, planning and removal.
- Restarting the isolated API invalidated the previous reference (410). Reattaching and resending the same dates and text preserved the interpreted window and attributes.
- The eight-camera preview passed the archive workspace browser checks at 1440 and 390 pixels. Its updated worker detected ten candidates on the same frame without submitting a search.
- No migration was needed at revision `0027_archive_map_review`. On a database copy after four test plans, rolling back the API and upgrading again preserved sorted ID checksums for 45 plans, 26 requests, three map revisions, 15 journeys and 24 feature jobs. A historical text search returned 20 results on both versions.

## R9b — Retrieve from the existing index

Extend [archive retrieval](../../../app/api/archive_search.py) and the local [worker](../../../scripts/processing/archive_worker.py). Use the base appearance encoder and the exact preprocessing fingerprint used for indexed tracks. Validate vector dimension, normalization and model compatibility. Query encoding is the only new image inference needed at search time after person selection.

| Input | Retrieval decision |
|---|---|
| Description | Keep the existing semantic search, sorting and filters. |
| Photo, optionally with time or place text | Rank compatible tracks by appearance within the reviewed scope. A description and a text worker are unnecessary for this path. |
| Photo and descriptive attributes | Retrieve both appearance and semantic candidates independently. Combine ranks by track ID before applying the result limit. |

Start mixed retrieval with equal-weight reciprocal rank fusion, summing 1 / (60 + rank) for each list containing the track. Use one-based ranks, one entry per track per list and stable time and track-ID tie breaks. Keep the method and candidate depth versioned. Compare bounded shortlists against exhaustive development fixtures before fixing the depth. Preserve requested chronological ordering. Explain missing modality coverage and require explicit consent before dropping an input.

Apply site, recording revision, time, selected cameras, indexed attempts and feature compatibility before ranking. Recheck changed evidence before returning results. Preserve pinned-map association behaviour. The uploaded photo has no camera or travel time. A journey begins only after the operator locks an archive sighting.

**Acceptance**

- On a deterministic fixture, retrieve a visually similar track absent from the text shortlist. Change only the image, then only the description, and verify each changes the expected mixed ordering. Test ties, duplicated crops and scope exclusions.
- Exercise no coverage, partial coverage, zero candidates, model mismatch, unavailable worker, stale map and changed index. Never silently broaden scope or fall back to a different search mode.
- Compare text results with the baseline on unchanged data. Inspect work records for **zero new video jobs** from planning, search, refinement, replay and journey review. Distinguish unrelated scheduled work by ID.

### R9b local acceptance · 28 December 2026

**Passed for indexed retrieval.** The operator-facing **Share image** control and persistent review snapshots are still R9c work. There is no schema migration. Use an updated archive worker. The existing `all` and `text` roles can encode search inputs. An `ARCHIVE_ROLE=appearance` worker supports detection and image encoding without loading the text encoder or claiming ingestion jobs.

1. Carry the R9a session and reference headers through plan, edits, submission and GET `/v2/sites/{site}/search-requests/{request}/results`. A selected crop travels losslessly in memory to the worker. The query uses the indexed appearance encoder and descriptor pipeline. Model ID, preprocessing, dimension and unit norm must match.
2. Image-only plans pin tracking and appearance attempts. Combined plans also require the text index. Gaps remain visible. To drop an input, explicitly change the selection and review a new plan. Worker failure, expired images and changed evidence do not trigger fallback or video processing.
3. [Ranking](../../../app/search/archive_ranking.py) uses appearance cosine for images and equal-weight reciprocal rank fusion for combined requests. Each independent list contains at most 768 unique tracks. Sum one contribution per list using 1 / (60 + rank). The combined score is for ordering only. The response includes per-track ranks. Chronological searches scope each shortlist by time, compute relevance within it and present results in requested time order.
4. Lock a returned archive sighting to start a journey. The query photo has no camera, timestamp or path. Before R9c, repeating retrieval needs the live selection.

**Verification on an isolated database copy**

- [Ranking tests](../../../tests/unit/test_archive_ranking.py) compared a deterministic 1,000-track fixture against exhaustive top 100. Depths 100, 256, 512 and 640 matched 86, 59, 59 and 80 positions respectively. Both 700 and 768 matched all 100. We chose 768 for headroom. This bounded method can differ from exhaustive ranking on other archives.
- A real Sequence 1 camera 0 frame produced ten boxes. With a selected crop and a 12-second window starting at 12:46:04 Asia/Kolkata on 25 December 2026, both modes returned 20 unique tracks on partial coverage. Adding a red jacket description retained 17 of the 20. Both opened evidence and a journey from the top archive result. A warm run took 0.70 seconds for image and 1.22 seconds for combined results, excluding selection and planning. These are individual checks. R9h measures latency distributions and M17 evaluates accuracy.
- An appearance-only worker returned 20 tracks and repeated the same order with the text worker stopped. A single-camera scope excluded other cameras. An empty observation window returned zero candidates. No coverage blocked submission. Simulated stale map, attempt and model plans returned 409. Unit checks covered worker failure, invalid vectors, changed preprocessing, duplicated crops and stable ties.
- The historical text top 20 retained identical ordered track IDs, media IDs and scores. All 24 feature job IDs were unchanged across planning, refinement, submission, replay and journey checks. No new video work was created. The unit suite passed 166 tests with three optional dependency or weight skips.

## R9c — Deliver the search and History workflow

Build one [Search form](../../../web/search-plan.tsx) with **Share image**, **Set date and time**, **Set location** and **Plan this search**. Support choose, paste and drop, thumbnail, replace, remove and manual crop. For multiple people ask which person to use. Offer manual selection if detection fails. Explain local use and expiry beside the photo.

Show one proposal with the inputs, resolved site-local dates, cameras, search map and gaps. A single day covers local midnight to the next local midnight. Ask inline for missing or conflicting time and location. Retain unchanged inputs across follow-ups and tab switches. Invalidate stale proposals and ignore late responses from replaced images. Require confirmation before retrieval.

Persist a bounded snapshot of submitted result IDs, ordering, scope, versions and review links under the existing retention policy. Revalidate evidence access on replay. Show **Image**, **Text** or **Image + text** in History. Reopening a completed review uses saved references. Rerunning an expired image search requires reattachment. Keep raw photos and query vectors out of saved results.

**Acceptance**

1. Run the six input cases in EDIT-020, including a group photo, an overnight range and a date-only picker with an image. Confirm existing coverage queries still work.
2. Leave for Storage during planning, return, replace the image and submit once. Verify one request, correct crop and no lost edits. Repeat on mobile and by keyboard.
3. Play a match, lock it, review, export and reopen through History after expiry and restart. Test missing media and an expired review. Confirm no second inference on replay and no query photo in exports.

### R9c local acceptance · 28 December 2026

**Passed locally.** Open Search, use **Share image**, paste or drop a photo, and choose one person. A single detection is selected automatically. Use **Crop** to draw a box or adjust its edges with the keyboard. Leave the description blank for appearance search or add supported clothing and colour details. Choose a full day or explicit start and end dates in the site time zone. Check the proposed scope before confirming.

History shows the input type. Migration [0028](../../../alembic/versions/0028_search_replay.py) adds two nullable request fields. The first successful indexed result retrieval saves up to 100 ordered track, observation and media references with scores and optional ranks. The linked plan supplies scope, versions and map revision. Saved journeys remain linked to the request. Query photos, credentials and vectors are excluded. Older text reviews without saved references still require a worker on first opening.

The site crop retention period at save time sets the review deadline, defaulting to 30 days. Replay checks the deadline, reviewed index attempts, current recording, site, camera, time and evidence files. Missing or expired evidence blocks replay. Cleanup can remove expired references while retaining the expiry timestamp. A new photo search after expiry requires reattachment.

- The [Edge walkthrough](../../../scripts/processing/photo_search_browser.py) passed at 1440 and 390 pixels on an isolated copy with a real Sequence 1 group frame. It delays a planning response across a Storage visit, replaces the photo, adjusts the crop by keyboard and checks one submission with an empty prompt and full day. Both runs returned 20 possible matches, played a clip, locked a result, saved a reviewed journey, downloaded PNG and reopened History in order.
- Additional checks covered all six EDIT-020 cases, an ambiguous location, conflicting dates, coverage questions, a damaged photo, paste, drop, manual fallback and an overnight combined search. The same 24 feature job IDs remained throughout.
- After restarting the API with the worker stopped, History restored the ordered results and saved journey and produced a PDF. Simulated missing evidence and expiry returned 410. The [reference tests](../../../tests/unit/test_search_replay.py) also check missing files and mismatched IDs.
- The production build passed. The unit suite passed 168 tests with three optional dependency or weight skips. Full-site performance and accuracy checks remain scheduled separately.

## R9d — Simplify Setup

In [Registry](../../../web/registry.tsx) and [Archive setup](../../../web/archive-setup.tsx), remove both shortcut lists named in EDIT-021, the duplicate back link, **Site settings** and inline **Edit site**. Keep the global site selector. Provide first-site creation with time-zone confirmation and a separate administrative entry for creating or editing sites. Scope sidebar CSS to the sidebar.

| State | Primary experience |
|---|---|
| Empty | **Choose folder** on the server, with **Paste path** as an alternative. Show only relevant access guidance. |
| Selected | **Scan folder**, progress, then a summary of detected cameras, dates and exceptions. |
| Reviewed | **Connect and start indexing** with a short resource notice. Hold ambiguous files for correction. |
| Connected | Compact folder status, last scan, camera count and **Add folder**, immediately followed by **Background indexing**. Hide diagnostics and history until requested. |
| Disconnected | Identify the folder and offer **Retry**. Preserve mappings, pauses and indexed footage. |

Keep naming, preview, location, bulk assignment and per-camera indexing controls together. Separate indexing enabled from work actually running. For partial coverage with no schedule, explain the reason and offer an appropriate recovery action. Never restart intentional pauses or expand a fixed showcase range silently.

**Acceptance** — Start with zero sites. Connect two valid channels and one ambiguous one. Verify automatic preparation, correction, rescan and reconnect without duplicates. Test a paused camera, inactive schedule and failed worker. On a healthy connected eight-camera site the indexing summary is visible without scrolling at 1366 × 768 and 390 × 844. Check all eight shortcuts are absent.

### R9d local acceptance · 28 December 2026

**Passed locally.** Create the first site by confirming the recording time zone. For later changes use **Site administration** in the header. In Setup, choose a server folder or paste its path, scan, review the selection and connect. Unknown times can be supplied in the site time zone. The connected view separates folder access, searchable coverage and indexing activity.

- [Setup browser check](../../../scripts/processing/archive_setup_browser.py) used a disposable archive. The first run began with zero sites. Two dated files connected while a third waited for correction. Three automatic schedules appeared. Rescanning and temporarily disconnecting the test folder preserved camera IDs and the paused camera.
- Browser response overrides simulated worker access failure, a failed schedule and missing schedules. Retry and schedule review were available. Choosing a fixed range selected the two unpaused cameras and required operator review. This verifies recovery controls, not worker throughput.
- [Registration regression](../../../scripts/processing/archive_registration_browser.py) covered preview, recorder isolation, bulk assignment, discovery and automatic scheduling. The eight-camera preview showed 62% searchable with no active schedule. The progress bar fit above the fold at 1366 × 768 and 390 × 844. No range was expanded.

## R9e — Keep the map in view

Replace the stacked expanders with three toolbar controls. Use one side panel on desktop and a dismissible sheet on phones. Preserve selection, zoom, focus and draft state. Show the active search version independently of draft status.

- **Suggest once** reviews cameras, dates, clock validity, cost and coverage before starting. Keep progress, cancel, gaps and arrow review available.
- **Keep suggesting** shows on/off, last check and pending count. Open settings only to configure scope or pause checks.
- **Version history** shows dated changes, comparison and distinct latest and active badges. Restore into a draft with an unsaved-work warning.

**Acceptance** — Test an empty map, an older active version and a stale draft. Run one check without enabling recurring checks. Pause recurring checks without losing decisions. Accept, reject, protect and restore connections. Compare the active revision before and after. Only explicit search activation changes it. Verify arrows, trackpad zoom, keyboard dismissal, list view and returning from another tab.

### R9e local acceptance · 28 December 2026

The map toolbar opens one panel alongside the desktop map or in a dismissible sheet on phones. Escape and Close return focus to the toolbar. Automatic suggestions show their status, last check and pending connections before scope settings. Version history identifies the latest publication and the revision used for search. Restoring a version creates draft changes and prompts before replacing unsaved edits.

- The [R9e browser check](../../../scripts/processing/map_suggestions_browser.py) used a disposable API database to test empty maps, directed arrows, pinch input, list view, paused checks, protected and rejected connections, revision comparison, stale drafts and restore confirmation. Simulated generation responses exercised coverage gaps, progress, cancellation and review. Only explicit search activation changed the pinned revision.
- A live one-time check on two indexed SCOUT cameras completed one pair over 12:55–12:57 Asia/Kolkata with zero suggested connections. The check left recurring settings and search activation unchanged. This run verifies job execution. It supplies no accuracy measurement.
- The archive workspace browser regression passed at 1440 px and 390 px, including a tab change with a panel open. The production build passed. The unit suite passed 168 tests with three skips for optional dependencies or local weights.

## R9f — Make Storage safe to understand

Lead [Storage](../../../web/storage-panel.tsx) with whether indexing can continue, one search-data budget bar, disk space above reserve and one relevant action. Show unknown readings explicitly. Keep shared disk and site budget separate. State that original recordings stay in the archive.

Move breakdowns and forecasts into **Space details**. Explain recording age and inactivity separately in **How long to keep data**. **Free up space** previews affected cameras, dates, evidence and estimated savings. Keep clearing one camera, holding it and rebuilding distinct. Require fresh impact confirmation before destructive changes.

**Acceptance** — Exercise healthy, exhausted budget, low disk and failed readings. Cancel a preview and verify unchanged data. On a disposable copy, invalidate a stale preview, clear one camera, restart and rebuild. Compare original checksums, unaffected cameras, reviews and active map. Verify accurate missing-evidence warnings.

### R9f local acceptance · 28 December 2026

Storage leads with the site search budget and server disk space above the reserve. The overview reports unavailable readings explicitly and offers a relevant cleanup or refresh action. Space details, retention and cleanup open separately. Retention shows a date example and explains how last use differs from recording age.

- The [storage browser harness](../../../scripts/processing/storage_cleanup_browser.py) passed at desktop and narrow widths with simulated budget exhaustion, disk reserve pressure, unavailable disk data and a failed API refresh. A cancelled cleanup preview left the saved policy intact.
- On the disposable archive, stale and cross-camera confirmations were rejected. Clearing revoked a leased job. The API restart preserved the hold. A separate rebuild respected the site pause and restored all 48 eligible seconds for the selected camera. The checked source clip hash, other cameras' ready coverage and search map preference matched across the operation checks.
- Ten saved journey records remained available on the test site. Evidence endpoints returned 410 for unavailable previews and 200 for an available preview. The cleanup review explains that stored journeys can outlive their linked evidence.
- The production web build and desktop and phone draft-navigation checks passed. The unit suite passed 168 tests with three optional dependency or weight skips.

## R9g — Finish the seven-tab walkthrough

Carry R9d–R9f conventions into the remaining screens. Preserve existing routes, deep links, drafts and Back/Forward navigation.

| Area | Change and acceptance check |
|---|---|
| Navigation | Use visible tab names consistently. Refresh data in place and preserve focus, scroll and unsaved edits. Check tab changes during active requests and isolation on site change. |
| Cameras | Separate **Can play** from **Ready to search**. Keep shared time and visible range together. Verify late starts, hidden cameras and 8/8/6 paging. |
| Coverage | Show exact intervals and labelled gaps. Move stages under Details. **Search this interval** prefills camera and time for review without submission or losing a draft. |
| Results and History | Lead with clip, time, place and outcome. Put scores under **Why this result?** and job counts under Details. Explain uncertainty and open saved journeys directly. |
| Journey | Prioritize **Review next** and **Save**. Keep the selected visit synchronized between map, timeline and clip. Verify gaps, unsaved export labels and reviewed-only PNG/PDF output. |

### R9g local verification · 28 December 2026

- The camera wall separates playback availability from search readiness. The shared clock stayed aligned on eight real recordings. The simulated 22-camera test passed 8/8/6 paging, late starts, hidden cameras and filtered selection.
- Coverage labels recorded intervals, unindexed time and recording gaps. **Search this interval** opens a separate draft scoped to the exact camera and timestamps. The browser checks verified the proposed scope, no automatic search submission, preservation of an existing draft and Back/Forward navigation.
- Results show the camera, assigned location, time and footage controls before scores. **Why this result?** contains ranking details. History includes a direct link to the latest available saved journey and collapses processing counts under **Details**.
- The [R9g browser check](../scripts/coverage_journey_handoff_browser.py) passed at 1440 px and 390 px. Map, timeline and clip selected the same visit. Saved PNG and PDF downloads succeeded. A local edit to the review changed the report to **Unsaved review** and excluded the rejected visit. The archived review was left intact.
- The production build, R8a workspace browser regression and unit suite passed. Unit results were 168 passed and three optional dependency or weight skips.

## Owner review after R9g

Pause for the owner's review before R9h. Provide the running eight-camera site and walk through Setup, Cameras, Coverage, all three Search modes, History, journey review and export, Camera map and Storage. Collect requested changes and confusing steps in [EDIT](../../../docs/guides/EDIT.md). Agree what to fix now, implement it, repeat affected tests and record the owner's decision to proceed. Leave destructive tests on disposable copies. The independent R9h trial follows this review.

The [January 4 handover plan](../../../docs/architecture/archive_platform_implementation_plan.md#delivery-around-the-january-4-archive-handover) separates local development through the M16 candidate from full-site verification. Neither this review nor R9h requires the external drive.

## R9h — Local acceptance before M16

1. Run the production web build, unit and integration suites, updated R8 browser regressions and new R9 tests. Use disposable sites for mutations. Record build, environment, commands, failures and skips in a local acceptance report linked from this plan.
2. Repeat the [R7e rehearsal](scout_showcase_rehearsal.md) on the same eight cameras with map off and pinned. Measure first visible results separately for text, image and combined modes. Record cold starts and at least 30 warm runs per mode, median and p95, input size, coverage and worker load. Compare text with R8h-local. Investigate regressions and report any miss against the proposed five-second warm target. Do not claim identification accuracy from this rehearsal.
3. Repeat the labelled 22-channel interface fixture with IDs 0, 2 and 5–24. Compare exact page, filtered and all-camera selections. Check all seven tabs at both review widths, keyboard navigation, visible focus, readable contrast, long names, empty states, failed requests and retry.
4. Observe a first-time operator without coaching on a disposable installation. Ask them to connect a folder, explain readiness, pause one camera, run all three searches, reopen and export a journey, identify the active map and preview then cancel cleanup. Record task completion, wrong turns and assistance. Correct blocked tasks and repeat with a fresh operator. Automated tests cannot close this check.

**Exit decision.** Record pass, fail or pending for each stage with evidence. Require the critical workflows to pass unaided, zero cross-site leakage, zero search-created video jobs, unchanged source files and successful rollback on a copy. Keep unresolved failures visible. Start M16 only after local acceptance.

- **Local acceptance status (`cac43ff` + `DEF-H4H5-01` fix):** Combined technical and automated browser verification recorded in [LOCAL_RELEASE_ACCEPTANCE.md](../../../docs/architecture/LOCAL_RELEASE_ACCEPTANCE.md) (**Technical gates: PASS** across `186/186` performance benchmark, `24/24` D-01, 8-camera sync, 14-step map revisions, simulated `22/25`-cam layout, `333` unit + `16` integration tests, migration rollback, worker rebuild, and unchanged checksums). **Independent uncoached operator trial (§23) and owner review sign-off (§24) remain PENDING.**

## Release checks

During M16 verify offline model availability, worker failure recovery, role permissions, sign-out invalidation and restored History without temporary queries. With verified Sequence 2 MP4s, manifest and timestamp sidecars, combine full R7 and R8h-full with all three search modes during indexing and after completion. Recheck actual camera IDs, coverage, clock alignment, storage peaks, latency and crowded journeys. Keep Sequence 2 separate from tuning. Record these results before M16 sign-off.
