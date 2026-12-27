# PersonReId revised implementation plan

**Current roadmap for projectV2, revised for pre-indexing**

Keep R0 through R7 and the final M16 and M17 milestones. The original M0 through M15 records describe the earlier implementation. Complete the indexing foundation as part of R3 before starting the camera map.

**Product decision.** All video processing happens on a schedule before search. Use a fixed range for an offline showcase and continuous indexing of finalized recordings for a building. Search, follow-ups, History replay and person journeys use saved features and create zero video-processing jobs. Original footage stays on the recorder or mounted archive. PostgreSQL with pgvector stores the searchable features on the analysis server. [Capacity decision and evidence](../decisions/solution.md)

Read the [current product review](../guides/CURRENT_PRODUCT_REVIEW.md) for existing behaviour, [EDIT.md](../guides/EDIT.md) for requirements and [the blueprint](V2_PROJECT_BLUEPRINT.md) for underlying constraints.

## The experience to deliver

An installer connects a recording folder, reviews the cameras and their locations, sets an indexing schedule and sketches a map. An operator opens synchronized recordings, searches for “a person wearing a jacket”, supplies a time and place, checks a result against video and locks the sighting. PersonReId retrieves possible visits across the approved interval. The operator corrects the journey and exports a map that shows gaps. A site with continuous indexing can also request suggested camera connections.

R5 demonstrates the complete investigation on indexed development footage. R7 prepares the full showcase. Qualifying continuous 24-camera service is a separate R6 acceptance decision. The showcase can proceed once its own storage, indexing and search checks pass.

## Delivery sequence

| Stage | Product outcome | Revision log | Depends on |
|---|---|---|---|
| R0 | Protect the baseline, define data partitions and review the new navigation | 001, 002, 006 | M15 |
| R1 | Connect a folder and manage the resulting camera inventory | 003, 004 | R0 |
| R2 | Play recorded views together and edit locations on camera cards | 005, 006 | R1 |
| R3 | Verify search controls, repair media access and enforce indexed-only search | 007, 006 and capacity decision | R1, R2 |
| R4 | Draw, edit and publish a camera map | 008, 004 | R3 exit checks |
| R5 | Lock a sighting, investigate, correct and export a journey | 011, 010 | R2–R4 |
| R6 | Manage indexing and storage, qualify continuous service and add optional map suggestions | 009, 010 and capacity decision | R3 and R5 retention rules |
| R7 | Prepare the full showcase and rehearse with the base encoder | 001, 002–011 | R5, R6a demo checks and verified Sequence 2 footage |
| M16 | Package, secure and recover the installation | Original M16 plus revised setup | R7 for final acceptance |
| M17 | Fine-tune and integrate CLIP-ReID, then evaluate the frozen system | EDIT-001 and original M17 plus revised features | R0 protocol, M16 release candidate and verified Sequence 1 partitions |

Use the base encoder through M16. Optional map automation and building qualification can run alongside showcase preparation after the demo checks pass.

## R0 — Preserve the current product and define the revision

**Delivered for the local preview.** See [R0 baseline and verification](V2_R0_BASELINE.md). Verify and document the full data partitions when each is needed in R7 or M17.

- Record the baseline commit, migration version, model IDs, graph revision, archive assignments and representative existing searches. Include the current eight-camera preview and its known four-second gap per camera. Keep the local documentation changes with the project.
- Before schema changes, back up the database, configuration and managed evidence. Restore into an isolated workspace. Keep source footage read-only, isolate new cache files and retain the existing preview for comparison.
- Sketch the installation, Cameras, Search, Camera map, journey and Storage screens around the example above. Adopt **PersonReId** at the top left and remove the Legacy recordings shortcut. Preserve existing run data and direct access for migration and research. Keep Coverage and History behaviour stable.
- Define shared site time, camera and location IDs, recording revision, model version and graph revision across screens. Define who can configure sources, publish graphs, review footage and export evidence before building those actions. Enforce the permissions in M16 before shared deployment.
- Freeze the dataset protocol described below. Record prior use of footage for development and reserve independent examples for the final evaluation.

**Exit evidence.** A restored copy opens the same eight recordings and saved investigations. The revised navigation works at desktop and narrow widths. Capture the baseline screen flows, resource readings and planned metrics for later comparison.

## R1 — Installation and Setup

**Complete for mounted archives.** The local preview covers both folder orders, saved mapping rules, worker checks, resumable registration and opt-in discovery. See [R1 archive setup](V2_R1_ARCHIVE_SETUP.md) for verification and supported layouts.

Extend the registry and discovery services, keeping camera records stable when folders change. Use a first-run sequence of **Connect archive → Review cameras and dates → Assign locations → Camera map → Processing and storage → Check playback**. Link the map step to the shared editor when R4 lands. Existing sites should enter the workspace directly and be able to reopen setup.

1. Validate the server mount and worker access. Infer recorder, channel, location, calendar date and time from common folder layouts and filename patterns. Preview a frame and explain inferred values. Let a correction apply to every matching file.
2. Save reusable mapping rules and a resumable import job. Batch clear matches and list ambiguous dates, clock issues, corrupt files, overlapping recordings and unmatched channels for review. Avoid duplicate registrations after retries. Never silently assume capture time from the file modification date.
3. Add scheduled discovery of finalized files and manual rescan. Handle an outage separately from confirmed deletion. Preserve previous revisions. Registration makes video browsable. An indexing schedule starts feature processing.
4. Build a searchable camera table, assignment filters and location hierarchy. Reuse one location editor for setup and camera cards. Keep source and indexing controls. Move topology controls when R4 is ready so editing remains available throughout.

**Exit evidence.** Connect camera-first and date-first folders, including two recorders with the same channel number. Correct one rule, disconnect, reconnect, restart an import and add another day. Show accurate times, preserved manual names, no duplicate cameras and zero AI jobs from registration alone.

## R2 — Synchronized Cameras

**Implemented in the local preview.** See the [camera wall walkthrough and measurements](V2_R2_CAMERA_WALL.md) for the eight-camera demonstration and the timing limitations of the exports.

Use the V2 archive intervals and recording checks. Adapt the older playback controls to absolute site time. The current short clip API is useful for evidence review. Measure the cost of running it across many tiles before choosing a preview strategy.

- Drive all visible tiles from one clock. Start muted at the earliest available instant for the selection. Provide play all, pause, scrub, restart, focus and return to grid. A late camera waits for its start. A gap advances the shared clock and displays the next available time.
- Use bounded prefetching, lower resolution streams and cancellation on seek. Release hidden decoders. Keep the same clock when paging. Offer a smaller grid if the machine cannot sustain every feed.
- Put **Assign location** or an editable location under each camera. Distinguish reassignment from renaming a shared place. Save without restarting playback.

**Exit evidence.** Demonstrate staggered starts, gaps, adjacent files, a failed decoder, independent location edits and seeking across midnight. Record startup delay, drift, dropped frames, memory and CPU for 1, 4, 8 and the available full grid. Report the largest usable grid on the presentation machine.

## R3. Search and pre-indexing foundation

### R3a. Finish the search-controls verification

Date and location selection are implemented in the preview. Finish expiry, reopening History and parity between answering inline and setting filters first. Test ambiguous places, an overnight interval, a browser in another zone and missing footage. Carry the original English prompt, absolute time interval, site zone and selected locations through scope changes and follow-ups.

### R3b. Repair media access and measure scheduled processing

See [R3b implementation and local verification](V2_R3B_INDEXING_FOUNDATION.md) for worker configuration, restored evidence and benchmark results.

Align the native worker and backend on one preview-specific evidence directory. The audited request had 3,393 decodable images in the worker directory and 3,393 missing paths under the backend mount. Preserve both trees while reconciling their contents. Verify images and source timestamps through the API after restart.

Run a short fixed schedule against the existing eight-camera Sequence 1 archive. Measure unique fully searchable camera-hours per wall hour, timings by stage, storage growth and evidence failures. Test restart, retry and repeat discovery. Isolate text encoding from long video jobs if concurrent query timing requires it. Port the kit's roles and cross-track batching experimentally. Its patch fails to apply cleanly to the current worker. Preserve archive probes and verify equivalent descriptors and rankings before adopting batching. [Local findings and kit](../decisions/solution.md#2-verified-local-findings-that-affect-the-rollout)

### R3c. Enforce indexed-only search

See [R3c implementation and preview checks](V2_R3C_INDEXED_SEARCH.md).

Publish per-camera coverage when all required features have committed for the current recording revision and compatible models. Distinguish searchable empty intervals from pending, missing, failed and expired coverage. Offer **Search indexed footage** for the available portions and make gaps visible. Revalidate authorization, revisions and expiry at submission. Use a bounded read lease to keep evidence available while the operator reviews results.

Use the saved vectors for ranking. New text still needs encoding. Enforce zero video jobs for search submission, scope changes, follow-ups and History replay. Apply the same contract to R5 journeys. Show indexing progress and preparation estimates in Setup or Storage.

**Exit evidence before R4.** Verify result images and playback after restart. Demonstrate a fixed scheduled ingest and repeat queries with different text. Cover fully indexed, partial, missing, expired and replaced recordings. Check that foreground operations created zero feature jobs.

## R4 — Visual Camera map

The manual editor is available in the local preview. See [R4 usage and verification](V2_R4_CAMERA_MAP.md).

Create a canvas with an unplaced-camera list, location groups, draggable nodes, directional arrows, overlaps, pan, zoom and a connection inspector. Support unknown travel times, independent reverse travel, uncertainty and notes. Treat diagram position separately from physical distance. Sketching a map must work before indexing.

Persist draft layouts and versioned published relationships. Initialize existing sites from their current edges. Support undo, redo, validation, change preview, stale-edit handling and restoring an older revision as a new publication. Route installation and Setup to the same editor. Remove the duplicate topology form from Setup.

**Exit evidence.** Draw Gate → Lobby → Stairs and an overlapping lobby view. Publish, reopen and correct a route. Confirm that a nearby search uses the new graph and an older investigation still references its original revision. An unknown route must remain possible when reviewing a wider scope.

## R5 — Person investigation and export

The local preview covers locking, scope expansion, saved review and map export. See [R5 implementation and preview verification](V2_R5_PERSON_INVESTIGATION.md).

The main backend change is a new appearance search anchored to a selected track. Today's text results are limited before association. Grouping those cards cannot deliver a full investigation.

1. Add **Lock person**, a visible reference panel, change reference and unlock. Retain the lock through playback and map navigation within the investigation.
2. Offer the original time window and an editable scope including all site cameras. Preview indexed coverage and gaps before widening the search. Retrieve saved compatible features across the approved scope.
3. Retrieve compatible appearance vectors throughout the approved interval independently of the initial text limit. Show alternatives, repeated visits and simultaneous views. Apply the pinned topology and trustworthy time evidence. Handle absent descriptors and mixed model versions explicitly.
4. Save review decisions with the reference, evidence IDs, site, scope, map and model revisions. Present linked video, a timeline and numbered visits. Differentiate observed locations, possible matches, inferred links and gaps. Allow acceptance, rejection and correction without rewriting original results.
5. Export the reviewed map with a preview, time zone, visit list, uncertainty legend and coverage statement. Reuse suitable legacy report components. Apply retention rules before saving extra imagery and show missing or expired evidence.

**Exit evidence.** Find a valid visit outside the initial results, inspect it, reject a false link, revisit the same camera and export a corrected journey containing a gap. Also demonstrate a single sighting, expired evidence and a search with partial indexed coverage. Verify that Coverage and History still work as before.

## R6 — Storage, continuous indexing and automatic maps

### R6a. Operate the index on one server

The local operator workflow is available in Setup and Storage. See [R6a implementation and verification](V2_R6A_INDEXING_OPERATIONS.md) for the checks on disposable footage and the remaining installation qualification.

**Demo checks before R7.** Verify actual source bytes and space on every destination, including the Docker disk. Verify fixed schedules, persistent media and database data, worker startup and restored evidence. Protect the prepared showcase index through rehearsal.

**Storage and retention.** Keep recordings under recorder retention. Trial seven searchable days on SSD, with measured free-space reserves for WAL, temporary data and recovery. At 24 cameras the reference estimates are 253 to 504 GiB of derived data for seven days and 1,085 to 2,160 GiB for 30 days. The seven-day scenario at 128 MiB per camera-hour with an illustrative 100 GiB allowance and 25% free needs about 805 GiB usable. Measure actual usage before provisioning. Show originals, managed evidence, database growth and physical free space separately.

Show searchable coverage, indexing lag, queued work and retryable failures per camera. Implement incremental accounting and continuously drain expired evidence. Check the whole segment for active reads and protected evidence before deletion. Add versioned crop packs if loose-file overhead warrants it. Test retention, disk pressure, retries and cleanup catch-up on disposable data.

**Retrieval.** Start with exact ranking filtered by site, camera, time, source revision and model. Use bulk membership lookup and coalesced read leases for cached searches. Keep the 20,000-segment planning guard. Partition broad searches by actual segment counts and verify global distinct-track ranking against exact results. Evaluate approximate pgvector indexes if exact broad queries miss their target.

**Continuous-service qualification.** Measure sustained throughput with ingest, queries and cleanup active. Compare CPU and available CUDA, decode time, inference batching and bulk writes on the same footage. For 24 cameras, target 30 newly searchable camera-hours per elapsed hour in saturated replay and run a 72-hour live test. At this rate a two-hour outage takes about eight hours to catch up. If the host falls short, qualify a smaller camera count or schedule. Record actual lag, retention, accuracy and recovery before committing to a building deployment. [Capacity assumptions and acceptance tests](../decisions/solution.md)

### R6b — Generate camera map once

[R6b operator workflow, limits and verification](V2_R6B_MAP_SUGGESTIONS.md)

For continuously indexed footage, offer **Generate camera map** with camera and date selectors. Show available and missing evidence, additional computation, temporary and retained storage, remaining capacity and time estimates. Require confirmation. Provide progress, pause, resume and cancellation.

Build potential cross-camera transitions from compatible appearance features and observed times. Aggregate independent sightings across intervals, discount ambiguous matches and account for clock quality. Keep evidence generation independent of existing graph scores. Bound candidate comparisons and retain summaries plus representative examples. Show suggested direction, overlap, travel range and supporting clips. Leave unsupported cameras disconnected. An inferred connection does not locate a camera physically.

**Exit evidence.** Compare suggestions with independently checked routes. Measure link precision, recall, false links, capacity and runtime. Demonstrate similar clothing, bad clocks and incomplete coverage. Keep generation labelled experimental if the evidence is weak.

### R6c — Update suggestions as footage arrives

[R6c operator workflow, refresh behavior and verification](V2_R6C_AUTOMATIC_MAP_UPDATES.md)

Add an independent opt-in switch. Update affected evidence after indexing finishes. Use source revision and model version to avoid duplicate contributions and reconcile replacements. Preserve manual positions, protected edges and rejections. Show changes against the published map. The recommended default updates a draft and leaves publication to the operator.

**Exit evidence.** Import another interval, repeat it, replace a file and disable automatic updates. Show that repeated work produces no duplicate evidence, manual changes survive and previous searches remain reproducible to the extent their retained evidence permits.

## R7 — Full showcase with the base encoder

| Data | Planned use |
|---|---|
| Sequence 1 training | Fine-tune CLIP-ReID using labelled person crops. Exclude identities spanning reserved boundaries. |
| Sequence 1 validation and development | Select checkpoints, tune thresholds and debug workflows. Mark previously inspected examples as development evidence. |
| Sequence 1 held-out test | Final scoring after freezing models, map rules, evaluation protocol and release build. |
| Sequence 2 | Separate academic showcase using the verified roster and intervals. Planning target is 24 cameras at 20 minutes each. |

Keep original frames unchanged. Record camera, sequence, timestamps, frame ranges, identity exclusions, purpose and checksums in a versioned manifest. The current eight-camera pilot is a starting point. Recheck boundaries across additional cameras before expanding training. The previous inventory found 25 camera folders for Sequence 1 and 22 for Sequence 2. The local Sequence 2 extraction contains about two minutes each for eight cameras. Verify the supplied corpus before promising full coverage.

Develop the timestamp-aware converter on development footage early. Preserve source timing and gaps and map each output file to source frames. Use a documented demonstration calendar when absolute dates are unavailable. Run the full showcase archive through the same installer as an ordinary folder. Avoid hard-coded camera names, counts and paths.

Request the specific Sequence 2 showcase files at R7. Check footage duration, synchronization and disk space from the actual files. Schedule the full archive offline. Eight camera-hours are expected at the planning target. Allow roughly 6.6 to 12.9 hours of processing and 0.5 to 1 GiB of derived data before overhead. These are estimates. Reserve a day plus a separate rehearsal, then record the actual numbers.

**Exit evidence.** Account for all available footage and explain every gap. Verify evidence and saved vectors after restart. Rehearse at least 30 representative warm prompts with zero new video jobs and a proposed p95 below five seconds to the first visible results. Demonstrate person lock, camera map and reviewed export with the base encoder. Include generated suggestions if ready.

## M16 — Installation, access and recovery

Package the supported local deployment with pinned dependencies, model files, database upgrades, worker startup, source access checks and health diagnostics. Exercise first-run setup and upgrades separately. Enforce permissions for setup, searches, map publication, storage changes and export in both UI and API. Protect worker access. Record consequential actions.

Demonstrate offline startup with required files already installed, an interrupted job, a disconnected share, low disk space, backup restoration and rollback. Include graph layouts, review decisions, configuration, database and retained evidence in the recovery procedure. Reconcile external recordings after restore. Document supported folder formats and the limits of vendor web access.

**Exit evidence.** A second operator can install on a clean machine, configure a site, complete an investigation, recover from an interruption and restore a backup using the written guide. Verify that unauthorized actions are refused by the API.

## M17 — Fine-tuning, controlled evaluation and release decision

### M17a — Fine-tune and integrate CLIP-ReID

Begin after M16 acceptance. Request the specific Sequence 1 training and validation files at this point. Verify the manifest and identity boundaries before creating crops. Fine-tune the appearance encoder on training crops, choose the checkpoint on validation data and verify that it reloads in the application. Register it as a distinct model version and retain the base encoder for comparison and rollback.

Schedule appearance re-indexing and recompute dependent associations under the new model version before evaluating it. Reuse compatible tracking and semantic data. Verify that the tuned encoder can run the investigation and export workflow. Freeze the base and tuned configurations and the scoring protocol before opening the held-out test partition.

### M17b — Final evaluation and release decision

Agree on target accuracy, acceptable wait times and playback drift using development evidence before opening the final test split. Record the build, hardware, model fingerprints, data manifest, graph revision, cache state and all failures.

| Question | Evidence to report |
|---|---|
| Did fine-tuning help? | Base and tuned Rank-1, Rank-5 and mAP on identical cross-camera queries. |
| Does topology improve association? | Appearance alone, timing added, spatial evidence added and combined results on identical tracks. Report precision, recall, pair F1, IDF1 where supported, and false merges with counts. |
| Does topology save work? | Compare all cameras, operator selection and suggested scope. Report camera-minutes searched, candidates ranked, latency and missed relevant sightings. |
| Can operators trust a journey? | Visit precision and recall, wrong links, missing visits, corrections and whether the exported map matches the reviewed evidence. |
| Does automatic mapping help? | Compare generated links and travel estimates with separately verified routes. Evaluate on intervals separate from graph learning. |
| What can this machine handle? | Cold, warm, overlapping and scheduled work. Measure time to first and final result, p95, cache reuse, CPU, memory, disk growth, queue growth and synchronized playback drift. |

The earlier M8 sample found 16 correct links among 70 topology-assisted predictions. That makes human review and false-link measurement priorities. Every search must schedule zero new video-processing jobs. Query encoding and retrieval still take time.

For 32 cameras over 30 days, aligned five-minute segments total 276,480. The current per-plan ceiling is 20,000. Keep explicit scope limits and suggest narrower windows. Verify the R6 partitioned retrieval before offering month-wide searches. A 32-folder simulation only establishes source-handling behaviour. Report sustained indexing capacity before claiming continuous coverage.

**Exit evidence.** Deliver the reproducible evaluation report, sample exports, installation and recovery guide, known limitations and a recorded release decision. Report negative findings. If results drive further tuning, reserve new independent evidence for the next final assessment.

## Proposed defaults and review points

| Decision | Recommended starting point |
|---|---|
| Indexing | Fixed archive schedules for the demo and continuous schedules for qualified sites. |
| Searchable retention | Start with a seven-day pilot, subject to measured capacity and the site requirement. |
| Camera clock | Start at the earliest covered instant in the selection, showing gaps for late feeds. |
| Generated graph | Automatic updates off initially. When enabled, refresh a draft for review. |
| Person lock | Keep active for the browser session. Retain saved review metadata for 30 days. Images and recordings follow their existing storage policies. |
| Export | PNG map and PDF report first. Additional CSV, JSON and images are optional proposals. |

At each increment, provide a running browser link, a short operator walkthrough, changes since the prior build, measured checks and unresolved issues. Update the revision log and milestone tracker with evidence. Keep migrations additive and rehearse rollback on a copy. Pause a failing optional feature without losing the working manual investigation flow.

**Next implementation session.** Start R3b with the existing eight-camera Sequence 1 footage. Fix media access and benchmark a short fixed ingest while completing the R3a checks. Finish R3c before the visual map. Request Sequence 2 when R7 starts and the specific training and test partitions at M17.
