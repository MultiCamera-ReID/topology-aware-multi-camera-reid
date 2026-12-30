# Camera review and person search — incremental implementation plan

**Status** Steps 01 through 14 are implemented. Step 15 automated rehearsal and rollback passed. Independent walkthroughs and promotion remain pending. See the [release record and product review](../reports/product_review_release_record.md). See the [design review](../design/baseline_screen_review.md), [camera grid guide](../../../docs/guides/camera_grid.md), [semantic search validation](../../../docs/guides/semantic_search.md), [person story guide](../../../docs/guides/person_story.md), [camera graph guide](../../../docs/guides/camera_graph.md), [manual calibration guide](../../../docs/guides/map_revisions.md), [match review and calibration results](../../../docs/guides/match_review.md) and [Person Map guide](../../../docs/guides/person_map.md). The [independent training work](parallel_ui_and_clipreid.md) can continue throughout.

## Target user experience

| Screen | Primary interaction | What the user sees next |
|---|---|---|
| Cameras, the landing page | Open a recording session or select **Upload camera videos** when empty | A synchronized grid and one timeline. Clicking a person opens their history. |
| Person Search | Type a description, paste a screenshot, drop an image or select a file | One representative image per candidate person, or an explicit no-match result. |
| Person Details | Choose a card, inspect sightings and select **Lock person** | A chronological story with timestamps, camera names, scores, uncertainty and original footage. |
| Camera Map | Inspect the graph generated after processing, configure it or place cameras on a floor plan | Directed routes with timing evidence, reliability and version history. |
| Person Map | Follow a locked person through the recording | Hoverable camera nodes, ordered visits, inferred transitions, journey playback and export. |

Keep **Cameras**, **Person Search** and **Camera Map** in the top navigation, with a session selector, processing status and settings. Show **Sightings**, **Timeline** and **Person Map** inside a selected person's view. Preserve search state on Back. Put evaluation and technical identifiers in a secondary research view.

Use white surfaces, off-white canvas `#F5F9F9`, dark text `#102A2A`, turquoise primary actions `#0F766E` and pale turquoise selection `#CCFBF1`. Reserve amber and red for uncertainty and errors. Pair colour with visible labels and icons. Prioritize footage over counters. Provide keyboard focus and tap equivalents for hover actions.

## Architecture and constraints

- **Recommended frontend** — React, TypeScript, Vite and Tailwind in a new `web/` directory. Use HTML video and a canvas or SVG overlay, a typed FastAPI client and React Flow for graph editing. Start with a small component set. Retain `app/ui/` and the Phase 8 Docker service until the new experience passes the walkthrough.
- **Keep the working backend** — Extend `app/api/contracts.py`, `app/api/runs.py` and the existing PostgreSQL/pgvector schema through additive Alembic migrations. Preserve the current API for Streamlit. Keep model execution in workers. Run the new frontend on a separate loopback port with a same-origin API proxy.
- **Scope** — Recorded sessions with one to eight cameras initially, matching current contracts. A session contains sources, clock offsets and processing runs. A run pins the source revision, graph, encoder, thresholds and results. Keep the sealed test closed. Use synthetic fixtures and approved private validation footage.
- **Existing gaps** — The current worker reads pre-staged video files. The UI uses sampled previews. Search accepts a track or a compatible 1,280-dimensional vector. Arbitrary video jobs currently create an empty graph, and `scripts/processing/associate.py` rejects calibrated video graphs. Each gap requires a backend change before the corresponding UI can be considered complete.

## Delivery sequence

Treat each numbered increment as a separate reviewable change. Split API and UI work into smaller commits where useful. Check a box only after its acceptance test passes. Keep the previous working view accessible throughout.

### Milestone A — Get a working camera page early

#### 01. Preserve the reference and agree on screens

- [x] Record the starting commit, service ports, frozen model ID, graph ID, source run and one query's top results. Verify database backup and restoration in an isolated environment. Keep private evidence outside Git.
- [x] Draw the empty landing page, populated grid, search results, locked person and map screens using synthetic content. Include loading, partial footage, errors, no match and unavailable scores. Review desktop and narrow layouts before building components.
- **Pass when** the [Phase 8 walkthrough](../../../docs/guides/scout_demo_walkthrough.md) still works and a user can follow both upload-first and search-first flows in the wireframes.

#### 02. Build the application shell and read-only camera grid

- [x] Add the frontend service, navigation, typography, reusable controls, route state and API error handling. Use existing runs and sources to populate a temporary session selector. Keep the last valid selection on refresh.
- [x] Show camera names, timestamps, processing state, full-screen action and 1/2/4/8 layouts. Use existing recorded previews through a scoped media API. Only show the empty upload state after a successful empty response. Label sampled playback clearly.
- **Pass when** a real eight-camera run and an empty installation both render correctly. An offline API shows Retry and recovery options. The existing Streamlit URL still works.

**Verification** - Chrome loaded all eight real validation cameras, tested each layout, expanded a view, restored frame 8401 on refresh and opened the selected run in Streamlit. The narrow layout passed at 390 pixels. Intercepted empty and failed responses showed distinct states and Retry recovered. Preview scope and Streamlit regression tests passed.

#### 03. Connect replay to existing person evidence

- [x] Use the frame, history, crop, ranking and decisions endpoints for the first complete interaction. Align overlays to the rendered image including black bars and resizing. Allow box selection and an accessible person list.
- [x] Display stable aliases such as **Person 24** for predicted groups within the selected run. Store the mapping independently of sorting and filtering. Keep local track IDs and internal keys in developer evidence only.
- **Pass when** selecting a person on validation frame 8400 opens the correct recorded journey, and returning restores the frame, camera arrangement and selection. Check against the saved Phase 8 query.

**Verification** - Person 237 at Camera 01, frame 8400, matched the saved journey and ranking responses exactly. Chrome checked all 12 crops, box alignment in grid and expanded views, keyboard selection and return to the original camera page. See the [camera grid guide](../../../docs/guides/camera_grid.md).

**Demo A** — Open recorded cameras, select a person and inspect their history. This is the first usable version and requires no GPU training.

### Milestone B — Accept new recordings and process them end to end

#### 04. Introduce recording sessions and upload

[Recording session guide](../../../docs/guides/recording_sessions.md)

- [x] Add session, camera and media records with server-generated IDs, display names, checksums, duration, dimensions, time base, start time, timezone and per-camera offsets. Associate existing runs with sessions without changing predictions. Version changes to source timing.
- [x] Support drag-and-drop multi-video upload, rename, preview, retry and removal before processing. Probe actual media, constrain type, size and storage, isolate partial uploads and reject invalid paths. The backend currently mounts artifacts read-only. Use a dedicated private media volume shared with the native worker.
- **Pass when** two recordings with identical filenames in different sessions cannot collide. Test invalid media, duplicate cameras, interrupted upload, insufficient space and the eight-camera limit.

#### 05. Start processing and show progress

[Launcher, queue and recovery guide](../../../docs/guides/recording_sessions.md#start-processing)

- [x] Connect upload completion to registration and a background worker that claims pending jobs through existing leases. Keep the native resume path. Show queued, processing, failed, retry and completed states with stage progress and actionable errors.
- [x] Use idempotency keys and immutable source references. Preserve successful checkpoints. Distinguish camera media readiness, search index readiness and graph readiness.
- **Pass when** a new user can upload two videos, start processing and see searchable results without running shell commands. Restart the worker mid-job and confirm no duplicated runs or observations.

#### 06. Deliver continuous synchronized playback

[Player and preview preparation](../../../docs/guides/continuous_playback.md). Local marker rehearsal passed. Full SCOUT playback on the presentation machine remains to be verified.

- [x] Prepare browser-compatible, seekable media for uploads and approved SCOUT frames. Preserve source-to-preview timestamp mapping. Serve authorized range requests and bounded overlay windows. Add play, pause, step, seek, speed, rewind, full screen and overlay toggles.
- [x] Drive each camera from a common session clock using real timestamps and offsets. Handle unequal frame rates, gaps, different durations and unavailable media. Decode only visible streams and retain sampled fallback.
- **Pass when** known synchronization markers align within one source frame after seeking and pausing. Measure drift, memory and dropped frames during eight-camera playback on the presentation machine. Show gaps explicitly.

**Demo B** — Start with an empty page, upload videos, process, revisit the session and play synchronized footage.

### Milestone C — Search and inspect a person

#### 07. Build a person-level gallery and image search

- [x] Aggregate candidate tracks by run and predicted identity. Pick a query-relevant, clear, sufficiently large, minimally occluded representative crop. Show camera count, sighting count, best score and first/last times. Implement person-number lookup and camera/time filters.
- [x] Support Ctrl+V, drag-and-drop and file selection. Read clipboard images only on user paste. Detect people, allow choosing among boxes or adjusting a crop, and handle zero detections. Discard temporary queries after use by default.
- [x] Encode with the run's matching encoder and preprocessing in the worker. Search the compatible index. Handle unavailable checkpoints and avoid mixing model versions. Permit same-camera results for external images where appropriate.
- **Pass when** a multi-person screenshot lets the user select one subject, repeated detections yield one card per group, and a weak or absent match produces a clear no-match state with optional lower-ranked results.

[Image search guide](../../../docs/guides/image_search.md). Synthetic acceptance passed with mocked browser responses and separate local detector and encoder checks. A live Chrome check on SCOUT validation footage ranked the expected recorded group first and grouped two camera sightings. A blank image returned no confident match but scored just below the cutoff. Broader validation and cutoff calibration remain open.

#### 08. Add natural-language search

- [x] Add a separate frozen CLIP text and image retrieval index with matching preprocessing, projection and normalization. Keep it versioned independently of the 1,280-dimensional Re-ID index. Stage 1 identity prompts do not implement free-text search.
- [x] Support descriptions such as “person wearing a red shirt” and “person carrying a black backpack”. Aggregate image scores into ranked person cards. Support text plus a selected image using separately validated score fusion. Preserve filters and query context.
- [x] Search broadly for an unanchored prompt. Apply topology when a time and camera anchor or selected sighting exists. Keep an appearance fallback for sparse routes.
- **Pass when** a held-out validation query list covers colours, accessories, similar outfits and absent attributes. Record top-k relevance and false matches separately for text, image and combined queries. Document unsupported descriptions.

#### 09. Build the complete story and lock interaction

- [x] Show a representative image, first and last appearance, unique camera count and ordered visits. Default to one card per continuous sighting. Add paginated **All detections** from recorded observations, with on-demand frames beyond the saved representative crops.
- [x] Hover, focus or tap to show the highlighted original frame and a short clip. Click to seek the corresponding camera. Provide timestamps, detector score, appearance similarity, association evidence and uncertain alternatives. Mark missing media.
- [x] Keep a locked person's highlight across cameras, timeline and map. Provide Unlock. Clear or explicitly remap the lock on run or session change. Locking never changes an assignment.
- **Pass when** repeated visits to one camera remain distinct, multiple simultaneous views work, Back preserves the search and a locked identity cannot leak into another session.

[Story and lock validation](../../../docs/guides/person_story.md) passed on saved SCOUT samples and synthetic continuous video. The full original SCOUT recording was unavailable for this check.

**Demo C** — Paste a screenshot or enter a description, choose a representative card, lock the person and inspect every available recorded appearance.

### Milestone D — Generate and use camera maps

#### 10. Generate an evidence-based camera graph

- [x] After initial tracking and appearance indexing, estimate directed links from reliable, independent cross-camera observations. Compute transition counts, time distributions, entry/exit evidence, overlapping visibility and uncertainty. Version the graph alongside the source run. Preserve the calibrated SCOUT path.
- [x] Explicitly support estimated, manual, calibrated and unknown graph versions in the worker, association verifier and ingestion checks. Keep a valid one-camera or insufficient-evidence state. Learn priors from separate development data for formal evaluation to avoid scoring on evidence used to build the graph.
- [x] Use speed constraints only when distance and calibration support them. Label estimated connectivity separately from physical floor positions. Display counts, travel-time ranges and evidence on hover.
- **Pass when** processing creates a graph or an explained insufficient-evidence result. A synthetic known route, overlapping pair and disconnected camera produce the expected outcomes.

#### 11. Add manual calibration and floor plans

- [x] Support drag-to-position camera nodes, directional links, overlap, blocked paths, distances, scale, speed assumptions and minimum/maximum travel times. Separate visual node movement from changes to scoring.
- [x] Start with PNG/JPEG floor plans. Add PDF and SVG through bounded, isolated rasterization before accepting them. Let users position cameras, calibrate scale, preview differences, save an immutable revision and revert.
- [x] Offer explicit reassociation using saved tracks and descriptors. Preserve the previous graph and results. Use a separate graph-change operation because encoder comparison currently requires an unchanged graph.
- **Pass when** a layout-only edit leaves scores unchanged, a route edit creates a new reviewable result and rollback reproduces the original view.

#### 12. Calibrate identity decisions and map-aware search

- [x] Compare appearance-only and topology-aware rankings on identical candidates. Show timing, score contributions, rejection reasons and unknown-route fallbacks. Measure search latency and lost positives before using graph-based pruning.
- [x] Use disjoint development examples to calibrate association probabilities and evaluate the proposed 85% review and 90% automatic-link thresholds. Measure false merges, missed links, precision, recall and calibration error. Keep raw similarity and qualitative bands until percentages are supported. Never treat cosine 0.90 as 90% accuracy.
- [x] Enforce time, overlap and group conflict checks before assigning a common Person number. Keep uncertain links separate. If manual merge/split is enabled, record reversible reviewer edits in a separate layer excluded from research scoring.
- **Pass when** two similar outfits on incompatible routes remain distinct, unsupported confidence displays as unavailable, and all decisions can be traced to their evidence. Record threshold choices and limitations.

#### 13. Build Person Map and journey playback

- [x] Highlight the locked person's ordered visits on the general graph or floor plan. Distinguish observed sightings, inferred connections, uncertainties, missing coverage and repeat visits. Do not draw a precise unseen walking path.
- [x] Hover or focus a node for all visits to that camera, crops, times and video. Inspect edges for observed gaps, expected timing and association confidence. Clicking a visit seeks its source. Journey playback advances clips and graph highlights together.
- **Pass when** the map, timeline and sightings grid agree on a route including a return visit, a gap and an uncertain transition.

**Demo D** — Generate a camera map, review or correct its configuration, then follow a locked person's predicted route with evidence.

### Milestone E — Export, verify and release

#### 14. Export investigation results

- [x] Deliver a printable PDF and PNG path map plus CSV and JSON sighting data. Include person alias, camera names, ordered visits, timestamps, time basis, transition evidence, score meanings, uncertainty, graph and model versions. Offer an optional MP4 journey montage where media permissions allow.
- [x] Default to a metadata-only report. Preview image inclusion, mark inferred routes, limit access and expire generated files. Keep SCOUT media within approved academic and closed demonstration use.
- **Pass when** exported paths and scores agree with the UI, including uncertain links and missing times. Verify image-free export, canceled export and a one-camera journey.

#### 15. Release rehearsal and fallback

- [x] Retain score comparisons, model version, performance, original predictions, faculty reference reveal and offline fallback. Rehearse both the frozen and registered candidate model when available. Delivery of the redesigned UI does not depend on training.
- [x] Run API and migration tests, browser flows, keyboard and touch checks, failure recovery and a clean Docker startup. Measure startup, search and playback on the presentation machine. Record the tested revision, session, run, reviewers and outstanding issues.
- [ ] Have both members independently complete upload, playback, text and paste search, lock, map inspection and export. Validate rollback to the original frontend with the existing data intact. Promote the new frontend only after sign-off.
- **Pass when** a reviewer completes the walkthrough without editing code, correcting predictions or accessing sealed examples.

## Parallel work and change control

Member A starts with increments 01–03 directly on `main`. Member B can continue the [GPU workflow](../../../docs/guides/clipreid_gpu_walkthrough.md). After the shared session and time contracts in 04, media work and search work can proceed independently against fixtures. After 05, graph estimation can begin alongside search. Integrate anchored search after 08 and 10, then Person Map after 09 and 12.

For each increment record the commit, test command, fixture or run, expected and observed behaviour, remaining issue and rollback step. Keep schema changes additive and separate changes to model predictions from presentation changes. Revisit the Phase 8 rehearsal after redesign. Reserve final model selection and sealed comparisons for the [Phase 9 protocol](scout_clipreid.md).
