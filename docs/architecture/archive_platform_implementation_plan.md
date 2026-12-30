# PersonReId revised implementation plan

**Current sequence and progress** are maintained in the [release tracker](FINAL_RELEASE_IMPLEMENTATION_PLAN.md). Use it when resuming work. See the [feature catalogue](../guides/FINAL_PRODUCT_FEATURES.md) for FP-001 through FP-020.

Keep R0 through R7 as the implementation baseline. R8 through R11 refine the operator workflow before installation and recovery. The original M0 through M15 records describe the earlier implementation.

**Product decision.** All video processing happens on a schedule before search. Use a fixed range for an offline showcase and continuous indexing of finalized recordings for a building. Search, follow-ups, History replay and person journeys use saved features and create zero video-processing jobs. Original footage stays on the recorder or mounted archive. PostgreSQL with pgvector stores the searchable features on the analysis server. [Capacity decision and evidence](../decisions/solution.md)

Read the [current product review](../guides/CURRENT_PRODUCT_REVIEW.md) for existing behaviour, [EDIT.md](../guides/EDIT.md) for requirements and [the blueprint](archive_platform_blueprint.md) for underlying constraints.

## The experience to deliver

An installer connects a recording folder. PersonReId discovers cameras and automatically prepares eligible recordings while the installer checks locations. The operator can watch footage immediately after registration, search prepared intervals and move between tabs without losing work. They can save a camera map and explicitly choose whether search uses it. After checking a result against video, they can lock a sighting, review possible visits and export a journey showing gaps.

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
| R7 | Prepare the full showcase and rehearse with the base encoder | 001, 002–011 | R5 and R6a demo checks. Full Sequence 2 footage for final acceptance |
| R8 | Simplify everyday operation and validate the 22-camera workflow | 012–019 | Local R7e rehearsal to start. Full R7 evidence for final acceptance |
| [R9](../../archive/project-history/architecture/operator_ui_revision_plan.md) | Search by photo, text or both and simplify all seven tabs | 020–024 | R8h-local. Complete R9a–R9h before M16 |
| [R10](../../archive/project-history/architecture/operator_experience_revision_plan.md) | Operator experience and investigation workflows | 028–040 | Reviewed R9g with fixes 025–027. Run R10k alongside R9h after R11h |
| [R11](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) | Operator reliability and Search correctness | 041–058 | R10j local baseline. Prepare the shared acceptance build in R11h |
| [Git handoff G1-G4](FINAL_RELEASE_IMPLEMENTATION_PLAN.md#git-handoff-before-m16) | Merge `projectV2` into `main`, tag the baseline and branch `projectV3` | Git and release history | After R11h, R9h and R10k local acceptance |
| M16 | Package, secure and recover the installation | Original M16 plus [operator improvements U1–U7](FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements) | G1-G4 complete to start. Require I1–I3, U1–U7 and D1–D3 for I4. EDIT-069 final calibration stays at A5 and EDIT-062 installer onboarding stays at F3. |
| R12, R13 and R14a | Language, commands and baseline retrieval | FP-001 through FP-007 and supporting features | After M16. R14a can run alongside assistant work |
| M17a | Select and integrate the appearance encoder | EDIT-001 and FP-016 | M16 sign-off, R14a and verified Sequence 1 partitions |
| R14b through R19 | Calibrated matching, topology, playback, cases, operations and usability | [Feature catalogue](../guides/FINAL_PRODUCT_FEATURES.md) | R14b follows M17a. R15 also requires R13. R18 capacity work can start after M16 |
| M17b and release | Independent evaluation and approved distribution | Frozen candidate | R19 freeze and verified evaluation data |

Use the base encoder through M16. Optional map automation and building qualification can run alongside showcase preparation after the demo checks pass.

## Delivery around the January 4 archive handover

The external drive is expected **4 January 2027**. Continue building the complete application on Sequence 1 cameras 0–7. The date determines when full-site testing can begin. It is neither a completion deadline nor permission to skip review. No full download is needed for local development. See the [verified input inventory](../guides/scout_dataset_split.md#local-readiness).

### Before the drive arrives

| Order | Work | Evidence needed to move forward |
|---|---|---|
| 1 | R9a–R9g local checks and owner review completed. | See [EDIT](../guides/EDIT.md#operator-review-before-m16) for the reviewed changes. |
| 2 | Retain the locally verified [R10a–R10j](../../archive/project-history/architecture/operator_experience_revision_plan.md) baseline. | The owner verified 200% browser zoom. |
| 2b | Implement [R11a–R11h](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) on the eight-camera preview and isolated copies. | Reproduce the audit findings, verify each edit and repeat the Search audit before operator acceptance. Use simulated channels for layout only. |
| 3 | Run R9h and R10k on the same candidate. | Record both decisions, independent operator trial, search timings, regressions and rollback. Resolve blocking failures before M16. Owner review and automated checks cannot replace the unaided trial. |
| 3a | Complete [Git handoff G1-G4](FINAL_RELEASE_IMPLEMENTATION_PLAN.md#git-handoff-before-m16). | Record the verified main revision, baseline tag and published `projectV3` starting revision. |
| 4 | M16 local implementation and release candidate. Build the development launcher, access controls, diagnostics, upgrade and recovery workflows described below. Use the base model. | Exercise a clean install and upgrade, role denials, offline operation, backup and restore on isolated copies. Record second-operator results and any unavailable environments. Keep the candidate versioned and full-site sign-off pending. |
| 5 | If time remains, prepare the evaluation software and test data paths locally. | Dry-run manifest checks, version switching, isolated re-indexing, rollback and report generation with fixtures or development data. Prepare scripts for the primary crop package and base-versus-tuned comparison. Keep the test split sealed. Training and checkpoint selection stay in M17. |

Use the existing indexed window for repeatable searches. Prepare additional intervals only on a disposable site with explicit limits. Test interrupted imports, a missing drive, low disk and cleanup there. Preserve the working preview, camera IDs, schedules and source files. Label simulated camera counts separately from real simultaneous streams. Eight cameras cannot establish 22-camera throughput or month-long retention.

### When the drive is available

1. **Inventory before importing.** If local work remains, verify the drive in parallel and continue the same review order. Check free space, readable files, camera IDs, frame continuity and timestamps against the [data plan](../guides/scout_dataset_split.md). Preserve originals. Accept verified MP4s with timing evidence or use R7a one camera at a time. Investigate missing or extra cameras before changing the expected roster.
2. **Rehearse on a separate site.** Keep the base release candidate and backup. Start with a short fixed window, measure derived bytes and processing time per camera-minute, then project disk and runtime including temporary files, database and rollback space. Resolve capacity shortfalls before expanding. Reuse the same verified archive and index across full R7, R8h-full and R9/R10/R11 release checks.
3. **Test and revise.** Measure all real channels during indexing and after completion. Verify coverage, sync, peak storage, queue recovery, search latency, zero search-created video jobs, map and journey usability, exports, disconnect and restore. Record build, hardware, data manifest and observed limits. Log issues in EDIT, fix them and rerun affected local and full-site checks. Repeat owner review for changed workflows and rebuild the candidate if needed. Keep accuracy cases separate from operational debugging.
4. **Sign off M16 only after both local and full-site evidence pass.** Continue with R12, R13 and R14a under the release tracker. If the drive is late or incomplete, keep the local candidate available and list the missing evidence. Do not substitute duplicated clips for real coverage or report final accuracy.

## R0 — Preserve the current product and define the revision

**Delivered for the local preview.** See [R0 baseline and verification](../../archive/project-history/architecture/revision_baseline.md). Verify and document the full data partitions when each is needed in R7 or M17.

- Record the baseline commit, migration version, model IDs, graph revision, archive assignments and representative existing searches. Include the current eight-camera preview and its known four-second gap per camera. Keep the local documentation changes with the project.
- Before schema changes, back up the database, configuration and managed evidence. Restore into an isolated workspace. Keep source footage read-only, isolate new cache files and retain the existing preview for comparison.
- Sketch the installation, Cameras, Search, Camera map, journey and Storage screens around the example above. Adopt **PersonReId** at the top left and remove the Legacy recordings shortcut. Preserve existing run data and direct access for migration and research. Keep Coverage and History behaviour stable.
- Define shared site time, camera and location IDs, recording revision, model version and graph revision across screens. Define who can configure sources, publish graphs, review footage and export evidence before building those actions. Enforce the permissions in M16 before shared deployment.
- Freeze the dataset protocol described below. Record prior use of footage for development and reserve independent examples for the final evaluation.

**Exit evidence.** A restored copy opens the same eight recordings and saved investigations. The revised navigation works at desktop and narrow widths. Capture the baseline screen flows, resource readings and planned metrics for later comparison.

## R1 — Installation and Setup

**Complete for mounted archives.** The local preview covers both folder orders, saved mapping rules, worker checks, resumable registration and opt-in discovery. See [R1 archive setup](../../archive/project-history/architecture/archive_setup.md) for verification and supported layouts.

Extend the registry and discovery services, keeping camera records stable when folders change. Use a first-run sequence of **Connect archive → Review cameras and dates → Assign locations → Camera map → Processing and storage → Check playback**. Link the map step to the shared editor when R4 lands. Existing sites should enter the workspace directly and be able to reopen setup.

1. Validate the server mount and worker access. Infer recorder, channel, location, calendar date and time from common folder layouts and filename patterns. Preview a frame and explain inferred values. Let a correction apply to every matching file.
2. Save reusable mapping rules and a resumable import job. Batch clear matches and list ambiguous dates, clock issues, corrupt files, overlapping recordings and unmatched channels for review. Avoid duplicate registrations after retries. Never silently assume capture time from the file modification date.
3. Add scheduled discovery of finalized files and manual rescan. Handle an outage separately from confirmed deletion. Preserve previous revisions. Registration makes video browsable. An indexing schedule starts feature processing.
4. Build a searchable camera table, assignment filters and location hierarchy. Reuse one location editor for setup and camera cards. Keep source and indexing controls. Move topology controls when R4 is ready so editing remains available throughout.

**Exit evidence.** Connect camera-first and date-first folders, including two recorders with the same channel number. Correct one rule, disconnect, reconnect, restart an import and add another day. Show accurate times, preserved manual names, no duplicate cameras and zero AI jobs from registration alone.

## R2 — Synchronized Cameras

**Implemented in the local preview.** See the [camera wall walkthrough and measurements](../../archive/project-history/architecture/camera_wall.md) for the eight-camera demonstration and the timing limitations of the exports.

Use the V2 archive intervals and recording checks. Adapt the older playback controls to absolute site time. The current short clip API is useful for evidence review. Measure the cost of running it across many tiles before choosing a preview strategy.

- Drive all visible tiles from one clock. Start muted at the earliest available instant for the selection. Provide play all, pause, scrub, restart, focus and return to grid. A late camera waits for its start. A gap advances the shared clock and displays the next available time.
- Use bounded prefetching, lower resolution streams and cancellation on seek. Release hidden decoders. Keep the same clock when paging. Offer a smaller grid if the machine cannot sustain every feed.
- Put **Assign location** or an editable location under each camera. Distinguish reassignment from renaming a shared place. Save without restarting playback.

**Exit evidence.** Demonstrate staggered starts, gaps, adjacent files, a failed decoder, independent location edits and seeking across midnight. Record startup delay, drift, dropped frames, memory and CPU for 1, 4, 8 and the available full grid. Report the largest usable grid on the presentation machine.

## R3. Search and pre-indexing foundation

### R3a. Finish the search-controls verification

Date and location selection are implemented in the preview. Finish expiry, reopening History and parity between answering inline and setting filters first. Test ambiguous places, an overnight interval, a browser in another zone and missing footage. Carry the original English prompt, absolute time interval, site zone and selected locations through scope changes and follow-ups.

### R3b. Repair media access and measure scheduled processing

See [R3b implementation and local verification](../../archive/project-history/architecture/indexing_foundation.md) for worker configuration, restored evidence and benchmark results.

Align the native worker and backend on one preview-specific evidence directory. The audited request had 3,393 decodable images in the worker directory and 3,393 missing paths under the backend mount. Preserve both trees while reconciling their contents. Verify images and source timestamps through the API after restart.

Run a short fixed schedule against the existing eight-camera Sequence 1 archive. Measure unique fully searchable camera-hours per wall hour, timings by stage, storage growth and evidence failures. Test restart, retry and repeat discovery. Isolate text encoding from long video jobs if concurrent query timing requires it. Port the kit's roles and cross-track batching experimentally. Its patch fails to apply cleanly to the current worker. Preserve archive probes and verify equivalent descriptors and rankings before adopting batching. [Local findings and kit](../decisions/solution.md#2-verified-local-findings-that-affect-the-rollout)

### R3c. Enforce indexed-only search

See [R3c implementation and preview checks](../../archive/project-history/architecture/indexed_search.md).

Publish per-camera coverage when all required features have committed for the current recording revision and compatible models. Distinguish searchable empty intervals from pending, missing, failed and expired coverage. Offer **Search indexed footage** for the available portions and make gaps visible. Revalidate authorization, revisions and expiry at submission. Use a bounded read lease to keep evidence available while the operator reviews results.

Use the saved vectors for ranking. New text still needs encoding. Enforce zero video jobs for search submission, scope changes, follow-ups and History replay. Apply the same contract to R5 journeys. Show indexing progress and preparation estimates in Setup or Storage.

**Exit evidence before R4.** Verify result images and playback after restart. Demonstrate a fixed scheduled ingest and repeat queries with different text. Cover fully indexed, partial, missing, expired and replaced recordings. Check that foreground operations created zero feature jobs.

## R4 — Visual Camera map

The manual editor is available in the local preview. See [R4 usage and verification](../../archive/project-history/architecture/camera_map.md).

Create a canvas with an unplaced-camera list, location groups, draggable nodes, directional arrows, overlaps, pan, zoom and a connection inspector. Support unknown travel times, independent reverse travel, uncertainty and notes. Treat diagram position separately from physical distance. Sketching a map must work before indexing.

Persist draft layouts and versioned published relationships. Initialize existing sites from their current edges. Support undo, redo, validation, change preview, stale-edit handling and restoring an older revision as a new publication. Route installation and Setup to the same editor. Remove the duplicate topology form from Setup.

**Exit evidence.** Draw Gate → Lobby → Stairs and an overlapping lobby view. Publish, reopen and correct a route. Confirm that a nearby search uses the new graph and an older investigation still references its original revision. An unknown route must remain possible when reviewing a wider scope.

## R5 — Person investigation and export

The local preview covers locking, scope expansion, saved review and map export. See [R5 implementation and preview verification](../../archive/project-history/architecture/person_investigation.md).

The main backend change is a new appearance search anchored to a selected track. Today's text results are limited before association. Grouping those cards cannot deliver a full investigation.

1. Add **Lock person**, a visible reference panel, change reference and unlock. Retain the lock through playback and map navigation within the investigation.
2. Offer the original time window and an editable scope including all site cameras. Preview indexed coverage and gaps before widening the search. Retrieve saved compatible features across the approved scope.
3. Retrieve compatible appearance vectors throughout the approved interval independently of the initial text limit. Show alternatives, repeated visits and simultaneous views. Apply the pinned topology and trustworthy time evidence. Handle absent descriptors and mixed model versions explicitly.
4. Save review decisions with the reference, evidence IDs, site, scope, map and model revisions. Present linked video, a timeline and numbered visits. Differentiate observed locations, possible matches, inferred links and gaps. Allow acceptance, rejection and correction without rewriting original results.
5. Export the reviewed map with a preview, time zone, visit list, uncertainty legend and coverage statement. Reuse suitable legacy report components. Apply retention rules before saving extra imagery and show missing or expired evidence.

**Exit evidence.** Find a valid visit outside the initial results, inspect it, reject a false link, revisit the same camera and export a corrected journey containing a gap. Also demonstrate a single sighting, expired evidence and a search with partial indexed coverage. Verify that Coverage and History still work as before.

## R6 — Storage, continuous indexing and automatic maps

### R6a. Operate the index on one server

The local operator workflow is available in Setup and Storage. See [R6a implementation and verification](../../archive/project-history/architecture/indexing_operations.md) for the checks on disposable footage and the remaining installation qualification.

**Demo checks before R7.** Verify actual source bytes and space on every destination, including the Docker disk. Verify fixed schedules, persistent media and database data, worker startup and restored evidence. Protect the prepared showcase index through rehearsal.

**Storage and retention.** Keep recordings under recorder retention. Trial seven searchable days on SSD, with measured free-space reserves for WAL, temporary data and recovery. At 24 cameras the reference estimates are 253 to 504 GiB of derived data for seven days and 1,085 to 2,160 GiB for 30 days. The seven-day scenario at 128 MiB per camera-hour with an illustrative 100 GiB allowance and 25% free needs about 805 GiB usable. Measure actual usage before provisioning. Show originals, managed evidence, database growth and physical free space separately.

Show searchable coverage, indexing lag, queued work and retryable failures per camera. Implement incremental accounting and continuously drain expired evidence. Check the whole segment for active reads and protected evidence before deletion. Add versioned crop packs if loose-file overhead warrants it. Test retention, disk pressure, retries and cleanup catch-up on disposable data.

**Retrieval.** Start with exact ranking filtered by site, camera, time, source revision and model. Use bulk membership lookup and coalesced read leases for cached searches. Keep the 20,000-segment planning guard. Partition broad searches by actual segment counts and verify global distinct-track ranking against exact results. Evaluate approximate pgvector indexes if exact broad queries miss their target.

**Continuous-service qualification.** Measure sustained throughput with ingest, queries and cleanup active. Compare CPU and available CUDA, decode time, inference batching and bulk writes on the same footage. For 24 cameras, target 30 newly searchable camera-hours per elapsed hour in saturated replay and run a 72-hour live test. At this rate a two-hour outage takes about eight hours to catch up. If the host falls short, qualify a smaller camera count or schedule. Record actual lag, retention, accuracy and recovery before committing to a building deployment. [Capacity assumptions and acceptance tests](../decisions/solution.md)

### R6b — Generate camera map once

[R6b operator workflow, limits and verification](../../archive/project-history/architecture/map_suggestions.md)

For continuously indexed footage, offer **Generate camera map** with camera and date selectors. Show available and missing evidence, additional computation, temporary and retained storage, remaining capacity and time estimates. Require confirmation. Provide progress, pause, resume and cancellation.

Build potential cross-camera transitions from compatible appearance features and observed times. Aggregate independent sightings across intervals, discount ambiguous matches and account for clock quality. Keep evidence generation independent of existing graph scores. Bound candidate comparisons and retain summaries plus representative examples. Show suggested direction, overlap, travel range and supporting clips. Leave unsupported cameras disconnected. An inferred connection does not locate a camera physically.

**Exit evidence.** Compare suggestions with independently checked routes. Measure link precision, recall, false links, capacity and runtime. Demonstrate similar clothing, bad clocks and incomplete coverage. Keep generation labelled experimental if the evidence is weak.

### R6c — Update suggestions as footage arrives

[R6c operator workflow, refresh behavior and verification](../../archive/project-history/architecture/automatic_map_updates.md)

Add an independent opt-in switch. Update affected evidence after indexing finishes. Use source revision and model version to avoid duplicate contributions and reconcile replacements. Preserve manual positions, protected edges and rejections. Show changes against the published map. The recommended default updates a draft and leaves publication to the operator.

**Exit evidence.** Import another interval, repeat it, replace a file and disable automatic updates. Show that repeated work produces no duplicate evidence, manual changes survive and previous searches remain reproducible to the extent their retained evidence permits.

## R7 — Full showcase with the base encoder

### R7a ? Video conversion

Convert available folders one camera at a time. Keep source hashes, video checksums and per-frame capture times. Check decoded counts and resume after interruption. [Conversion guide](../guides/scout_frames_to_video.md)

### R7b ? Archive readiness

Run the read-only audit from the repository root with FFprobe on PATH.

```powershell
python -m scripts.data.audit_scout_archive artifacts/r7a-sequence-2-preview/sequence_2
```

Review JSON for hashes, resolution, duration, frame count, playback rate, source gaps and decoded presentation times. Local mode allows subsets. Add `--full` for the complete roster and Sequence 2 frames 0?11959 per camera. Exit 1 indicates a failed audit. Compare capture clocks at shared frame numbers. A null spread requires more cameras. Review duplicate stamps and jumps over 250 ms. The initial 250 ms cross-camera limit is provisional. Confirm alignment visually using shared events.

Use `--mib-per-hour` to replace the initial 64.3 MiB per camera-hour estimate with R7c measurements. Free space refers to the video volume. Check database and evidence volumes separately. In Setup, preview discovery and review channel assignments and recording starts using a common demonstration date and each first source frame divided by 10 as the offset. Check playback against the sidecars.

### R7c — Scheduled indexing and capacity

The [local eight-camera run](../../archive/project-history/architecture/scout_indexing_capacity.md) completed with 24 cached jobs after worker restart. Use the same interval for R7d.

Register the reviewed interval in an isolated demo site. Run fixed pre-indexing with the base encoder. Measure elapsed time, camera-hours, failed intervals and growth of database, evidence and temporary files. Repeat after restart and check reuse.

### R7d ? Search and investigation

Measure warm search latency and video job counts. Review evidence timestamps, lock a sighting, follow its journey across cameras, correct links and check exported visits against playback.

### R7e ? Rehearsal and reporting

Save the archive report, model version, map revision, prompt timings, gaps and recovery observations. Rehearse locally, then repeat R7b through R7e on the full archive for the exit evidence below.

The [local Sequence 1 rehearsal](../../archive/project-history/architecture/scout_showcase_rehearsal.md) verified the browser workflow through export and history replay. The report contains the full Sequence 2 acceptance checklist.

| Data | Planned use |
|---|---|
| Sequence 1 training | Use 17,851 crops for the same 301 pilot IDs. The expanded 25-camera crop pool is a separate experiment. |
| Sequence 1 validation and development | Select checkpoints on 42 validation IDs. Record prior use of the eight-camera development footage. |
| Sequence 1 held-out test | Score the frozen model on the 48-ID labelled crop test. Keep 10 faculty fallback IDs reserved. |
| Sequence 2 | Separate academic showcase and system evaluation. The local annotation and timestamp roster covers 22 cameras at about 19 minutes 56 seconds each. |

Keep original frames unchanged and preserve frame-to-video timing. The [SCOUT data plan](../guides/scout_dataset_split.md) documents the audited camera roster, the identity splits and the exact inputs for R7, M16 and M17. Verify the full Sequence 2 source folders against this roster before conversion.

Use the R7a converter to preserve source frame order, capture-timestamp provenance and source-frame gaps. Because source timestamp files can contain duplicate timestamps, playback is sequenced at the verified 10 fps frame cadence; the sidecar retains each original capture timestamp for indexing. Use a documented demonstration calendar when absolute dates are unavailable. Run the full showcase archive through the same installer as an ordinary folder. Avoid hard-coded camera names, counts and paths.

Request synchronized Sequence 2 MP4s and their conversion manifest at R7, or retrieve the source frames one camera at a time. Check footage duration, synchronization and disk space from the actual files. The timestamp roster represents about 7.31 camera-hours. Reserve a day plus a separate rehearsal, then record actual indexing time and storage growth.

**Exit evidence.** Account for all available footage and explain every gap. Verify evidence and saved vectors after restart. Rehearse at least 30 representative warm prompts with zero new video jobs and a proposed p95 below five seconds to the first visible results. Demonstrate person lock, camera map and reviewed export with the base encoder. Include generated suggestions if ready.

## R8 Operator experience and archive controls

The [operator review](../guides/EDIT.md#operator-experience-after-r7e) defines the requested behaviour. R8a through R8h-local are closed for the local preview.

### Sequence and dependencies

Follow the table top to bottom for a single developer. The dependency column identifies the earliest safe start if tasks overlap.

| Stage | Edit | Deliverable | Requires |
|---|---|---|---|
| R8a | EDIT-012 | Preserve work across tabs | [Local R7e rehearsal](../../archive/project-history/architecture/scout_showcase_rehearsal.md) |
| R8b | EDIT-013 | Guided folder connection and camera inventory | R8a, R1 discovery and R2 playback |
| R8c | EDIT-014 | Automatic scheduling, progress and pause controls | R8b, R6a scheduler and storage limits |
| R8d | EDIT-017 and reset portion of EDIT-014 | Storage overview, safe cleanup and scoped rebuild | R8c pause and recovery behaviour |
| R8e | EDIT-015 | Persistent map drafts and explicit search opt-in | R8a, R4 versioning and R3c indexed search |
| R8f | EDIT-016 | Suggestions and version history | R8e, R6b and R6c |
| R8g | EDIT-018 | Locked-person review and export | R8e, R8d evidence handling and R5 |
| R8h-local | EDIT-019 | Integrated rehearsal and simulated 22-camera interface | R8a–R8g |
| R8h-full | EDIT-019 | Measured Sequence 2 showcase | R8h-local and verified R7b full archive. Run with R7c–R7e |

**Shared test rules**

- Develop with the existing Sequence 1 cameras 0–7 and the [documented two-minute rehearsal window](../../archive/project-history/architecture/scout_showcase_rehearsal.md). Keep the base encoder fixed. Use disposable sites, copies of recordings and a separate database for destructive, migration, restart and failure tests. Never clear the operator's index to obtain a benchmark.
- Before each stage, record the build, fixture, site, camera IDs and starting state. Add a regression test for the failure before fixing it where reproducible. Run affected service tests, the web build (`npm run build` in `web`) and browser checks. Verify keyboard use, visible focus, readable status without colour and reduced motion at desktop and narrow widths.
- For each acceptance test below, record pass, fail or blocked, expected and actual outcomes, supporting screenshots or logs and remaining limitations. Keep evidence free of sensitive footage in version control. Pass every listed test before marking a stage complete. Repeat the R8a navigation cases on each changed screen.
- Preserve indexed-only search. Compare job origins and IDs before and after search, follow-ups, History replay and journey review. Concurrent background activity is allowed. **Zero video jobs caused by these actions** is mandatory.
- Apply additive database changes with an upgrade and rollback rehearsal on a copy. Keep existing IDs, schedules, decisions and published versions. Check site boundaries in the API as well as the browser. Carry new permissions, settings and recovery cases into M16.

### R8a — Preserve work across tabs

**Build.** Start in `web/archive.tsx` and the page components. Separate pending form state, selected records and view positions from refreshed server data. Key state by signed-in operator, site and task. Retain request IDs and drafts in memory during navigation. Suspend hidden players and redundant polling. Never replay a submission or restore a confirmed destructive action. Provide an explicit reset, unsaved indicator and conflict recovery. Browser restart recovery is outside this session guarantee.

**Acceptance tests**

1. Type a jacket query, set dates and locations, visit History and return by sidebar and browser Back/Forward. Verify exact field values. Repeat after planning and during a running search. Preserve scope, results, scroll and focus with one submitted request.
2. Leave an unfinished location edit, coverage interval, playback position, map connection with undo history, storage form and locked review in turn. Return to each and compare values. Confirm hidden streams stop decoding and an active scan continues exactly once.
3. Change a server record while its draft is open. Returning shows the conflict and preserves the draft. Switch sites and sign out. Neither flow exposes another site's or operator's work. Returning never executes a pending delete or publish.

**Local closeout.** The production web build and the [browser regression](../../scripts/processing/workspace_navigation_browser.py) passed on the eight-camera Sequence 1 preview in Edge at widths of 1440 and 390 pixels. The regression checks prompt and date fields, focus, Back and Forward, History replay, Setup and Storage drafts, simulated concurrent Storage changes, map panel continuity, playback suspension, a saved locked journey and site switching. Held scan and search-planning requests each ran once while navigating in the simulated failure cases. A separate live run on the disposable R6c test site checked one archive scan through a Coverage detour. It returned HTTP 200 and eight camera folders. One indexed search submission returned HTTP 202 through a History detour, reattached to request `40e9032b-d076-4c1d-8b2a-3dcda3d95edf` and completed with six of six indexed jobs and zero queued, leased, failed or blocked. Carry account sign-out verification into M16 with the access controls.

### R8b — Connect a folder and identify cameras

Setup now shows the connection steps, offers a browser for readable server folders, keeps filename rules under troubleshooting, and presents camera mappings, previews, review counts and a connect action. The camera inventory supports location creation, assignment and removal for individual cameras or a reviewed selection.

**Local closeout.** The earlier eight-camera browser check passed at 1440 and 390 pixels. The [end-to-end rehearsal](../../scripts/processing/archive_registration_browser.py) then used copied short recordings on a disposable site. It tested the mounted folder boundary, an ambiguous file, a recently modified file, registration of two eligible clips, a duplicate rescan, source reconciliation, worker readability, a recorded camera preview and bulk location creation. The same channel name under two source roots kept distinct camera and source IDs. A bulk request with an unknown camera was refused without creating a location. The archive discovery unit tests passed.

**Build.** Simplify `web/archive-setup.tsx` around **Choose folder → Check recordings → Connect**. Use the existing archive setup, discovery and registry APIs. Offer permitted server locations and manual paths, explain recorder-only access, show sample frames and local times, and move filename rules under troubleshooting. Reuse stable source/channel mappings. Provide searchable rows, separate preview and indexing controls, location creation, bulk assignment and edit synchronization. Keep graph editing outside Setup.

Expose the durable registration event or reconciliation query R8c needs. Until R8c passes, keep the existing schedule controls working and avoid promising automatic preparation.

**Acceptance tests**

1. Connect two valid channels and one ambiguous folder. Verify both valid channels play with correct times. Resolve the third manually. Rescan twice with a duplicate, an unfinished file and a second recorder using the same channel number. No duplicates, premature registrations or merged recorders appear.
2. Try an unreadable share, worker-only access failure, unsupported format, invalid date and empty folder. Each shows an actionable explanation. Reconnecting preserves the catalogue and confirmed mappings.
3. Preview a row without changing indexing. Assign, rename and remove locations individually and in bulk. Verify camera IDs and previous investigations stay stable and the new labels appear in Cameras, map and Search. Unassigned cameras remain selectable.

### R8c — Start indexing automatically and explain progress

**Local implementation.** Newly connected guided sources follow finalized files. The scheduler enrolls each camera as soon as an eligible registration exists. Operators can pause the site, toggle individual cameras and select across pages. Site pause and camera preferences persist independently. Running leases may finish. The scheduler and worker claim query both check the pause settings. Existing sources retain their prior enrolment policy.

**Fresh rehearsal.** Site `ba9de6cf-e212-4115-961f-9bebbf4b0156` passed the guided browser run with automatic indexing. Registration, duplicate checks and bulk assignment used the ordinary API. An earlier recording arrived during pause. Following a backend restart, the site resumed with the disabled camera still off. Re-enabling it brought that camera to 36 of 36 searchable seconds. Disconnecting and restoring the disposable second recording folder produced and cleared the availability warning. The browser verified 48 of 60 seconds ready and a partial search using six cached stages. The 22-camera simulation also exercised unknown totals while scanning and recovery to a ready state.

The preview database upgraded through migrations 0022 and 0023. A disposable site with three cameras across two new folders received three automatic schedules. Two additional scheduler passes preserved schedule IDs and one camera pause. The eleven schedules on the existing eight-camera site remained operator-managed.

**Recovery evidence.** A 12-second earlier recording registered during a site pause. After a backend restart, Resume all respected the individual camera pause. A separate copied clip failed the worker timestamp check. Matching the test mirror timestamp to the original copy and retrying restored processing. All 36 eligible seconds on cam_1 became searchable, including the earlier clip. The site showed 48 of 60 seconds ready (80%) with one other channel paused. A second restart reproduced both pause preferences. A partial search reused six cached stages and left the site's 15 feature rows and 15 attempts unchanged.

**R8c local acceptance.** The [browser checks](../../scripts/processing/indexing_recovery_browser.py) cover scanning before totals arrive, 22 simulated cameras across 8/8/6 pages, a paused camera in the denominator, partial search and restart. The [PostgreSQL regression](../../tests/integration/test_indexing_progress.py) ran the application query against temporary tables. Overlapping intervals, an incomplete semantic stage and an independent camera pause gave 60 of 200 seconds ready (30%) both before and after pause.

An isolated Compose project upgraded from 0021 through 0023 and registered copied test footage through guided setup. With the evidence reserve above available capacity, the processing claim returned no lease and reported low space. Restoring the normal reserve allowed jobs to finish. Stopping the dedicated worker until its two-minute contact window expired left three jobs queued with no leases on the affected camera. Restarting the worker processed the new recording. A timestamp mismatch on a disposable file triggered a failed schedule. Restoring the original timestamp and resuming completed all three stages. A second recording folder was temporarily disconnected and restored. Only its cameras showed the warning.

A newly written video was held for one pass, registered once after the quiet period, then skipped on the next pass. The isolated run ended with three continuous schedules, 72 of 72 seconds searchable and 18 distinct feature jobs across 19 attempts, including the retry. The reserve test used a raised configuration threshold. The 22-camera test exercises interface behaviour. Full Sequence 2 throughput remains part of R8h-full.

**Build.** Connect finalized registrations to the existing scheduler through an idempotent reconciliation step. On a new connection, backfill eligible recordings oldest first and follow new arrivals. Reconcile after restart and rescan. Reuse compatible work and respect fixed demonstration ranges, intentional exclusions, retention boundaries, worker limits and free-space reserves. Migrate existing schedules without silently starting a historical backfill on an already configured site.

In `web/indexing-panel.tsx`, show a site summary, labelled coverage bars, last activity, backlog, global pause, independent camera switches and bulk actions across pages. Persist the site pause separately from camera preferences. Show progress from the union of fully searchable recording seconds per camera divided by eligible seconds. Keep paused and failed footage in scope, display gaps separately and distinguish new arrivals from initial progress. Hide estimates until measured. Link from Search to readiness without dropping the draft.

**Acceptance tests**

1. Connect a new archive without choosing dates or a schedule. Verify automatic jobs for every eligible camera, none for ambiguous or unfinished files. Finalize a file and repeat discovery after restart. Confirm one effective set of feature jobs per compatible segment. Upgrade an existing paused installation without creating new work.
2. With 100 eligible seconds on each of two cameras and 60 ready seconds on only one, show 30%. Duplicate intervals, partial feature completion and pausing the second camera never inflate the percentage. Show scanning when totals are unknown and caught-up time when ready.
3. Disable one camera, pause all, add recordings, restart and resume all. The disabled camera remains paused and playable. Re-enable it and process only missing eligible intervals. Show work draining safely and prevent dispatch while paused.
4. Simulate an offline worker, slow first job, full disk, failed segment and disconnected folder. Distinguish each state and demonstrate recovery. Search only the ready portion during backlog and verify no search-triggered processing.

### R8d — Explain storage and make rebuilds safe

**Local implementation.** Storage distinguishes the site budget from the evidence disk reserve. Manual cleanup requires a fresh review of the same eligible segments and policy. Storage and the per-camera indexing panel lead to the same camera reset form. The preview shows the date range, readable and unavailable recordings, estimated storage and rebuild time, running work and potentially affected saved reviews.

Migration 0024 records a reset hold per camera. Clear revokes active leases, retires only the selected camera's schedules, and queues its previews for removal. It keeps original recordings, the registry, maps and saved review rows. A rebuild explicitly removes the hold and starts at the earliest eligible recording per local source. Site pause and rolling retention still apply. Active legacy requests shared with other cameras must finish or be cancelled before a reset. Ordinary cache expiry does not set rebuild intent.

**Local checks.** The [browser harness](../../scripts/processing/storage_cleanup_browser.py) distinguishes disk pressure from a site budget overrun at desktop and narrow widths. On the isolated R8c database it rejected missing and stale cleanup reviews, rejected a confirmation used for another camera, and confirmed that cancelling a reset leaves coverage unchanged. Clearing rejected a delayed write from a revoked lease. The original checksum and the other cameras' searchable seconds stayed unchanged. A restart preserved the clear, and a reviewed rebuild respected the site pause. A separate confirmed policy cleanup expired one deliberately aged test segment without rescheduling it.

After restarting the isolated worker and lifting the site pause, the selected camera rebuilt all 36 eligible seconds. The standard local preview also passed opening camera reset from Background indexing, reviewing both types of cleanup and cancelling the camera review.

**Populated fixture.** An indexed search against two copied SCOUT clips produced a saved journey with an accepted sighting and a published map. After clearing, restarting and rebuilding one camera, the saved decision and published revision matched the originals, the source checksum matched and the other camera's evidence and indexed coverage stayed available. The cleared crop returned HTTP 410, and rebuilding restored 36 searchable seconds. A separate journey extended beyond its original search camera. Saving that review increased the selected camera's impact count and invalidated the earlier reset confirmation. Operator access checks remain part of M16 deployment verification.

**Build.** In `web/storage-panel.tsx`, separate original recordings, managed search data, shared disk capacity and saved reviews. Lead with whether indexing can continue. Explain retention in days and storage in readable units. Add one shared impact preview for cleanup, **Clear index** and **Clear and rebuild** from Storage and camera controls. Enforce scope, permissions and confirmation on the server. Block stale previews, drain old work and reject late writes. Keep a durable record of the affected scope so restart or rescanning cannot undo the operator's choice.

**Acceptance tests**

1. Simulate an exhausted site budget with free disk, then a disk reserve breach with budget available. Display the right constraint and recovery action. Verify overlapping counters are never added, forecasts require sufficient history and cancelling changes leaves settings intact.
2. On a disposable site, preview one camera's reset. Show dates, estimated space, source availability, affected evidence and rebuild cost. Cancel, change the scope and try a stale confirmation. No data changes. Refuse out-of-site requests.
3. Clear while a job is running, restart and rescan. Old writes cannot return. The camera stays paused. Compare original checksums, other cameras' features, saved decisions, map versions and shared references before and after. Explain missing evidence.
4. Rebuild only the selected camera from its earliest available footage. Honour global pause, surface missing clips and verify restored search coverage. Ordinary retention cleanup must not create an automatic rebuild loop. EDIT-014 closes here.

### R8e — Separate saving, publishing and using a map

**First increment.** The archive camera map in `web/topology-map.tsx` now saves drafts per site with version checks. A conflicting save keeps the editor open. Operators can load the latest saved draft or load the published map. Migration 0025 creates the draft table. Publishing a draft carries its saved copy forward when its content matches exactly. Published history stays available.

Two browser sessions on the isolated SCOUT site verified draft reload, retry after a failed save, rejection of a stale write, and recovery by loading the saved draft. Publishing created a new revision and left the earlier revision intact.

**Search activation.** Migration 0026 stores an independent site preference for a published revision. The default is off, including for existing sites. Camera Map explains the former behaviour and lets the operator choose a revision. Publishing keeps the selected revision pinned. Plans record both the revision and preference version. Submission rejects stale plans, and existing requests and journeys resolve the revision recorded when the search was planned.

With the map off, exact filters and camera selection still work. A nearby request proposes the named location and explains how to widen the scope. Appearance grouping and journey matching skip graph construction and scoring. With the map on, it can expand nearby scope, affect cross-camera association and rerank journey candidates. Text hits retain their appearance relevance score.

**Local checks.** On the indexed SCOUT fixture, the same nearby prompt proposed one camera when off and two with the connected revision enabled. An exact filter remained one camera. Publishing another revision kept the active choice. Switching off before submission required a new proposal, and replaying an already submitted request kept its prior search. An isolated unavailable-revision fixture blocked planning and recovered when the map was switched off. Real search grouping and journey matching used their recorded revision after the site setting changed. Unit tests exercised a known route that changes journey ranking and verified that graph construction and scoring are skipped when the map is off.

Browser checks verified activation, switching revisions, stale setting conflicts and persistence across reload. Search blocked a stale proposal and offered the location picker for reviewing its scope.

**Acceptance tests**

1. Save, reload and edit a draft from two sessions. Detect conflicts and recover a failed save. Publish version 1. Search stays off. Enable version 1, publish version 2 and verify the active version remains 1 until explicitly switched.
2. Use a fixture where a known edge changes ranking. Compare the same prompt off and on. Check actual graph calls, candidate scope, ranking, grouping and journey comparisons. Off bypasses all graph effects and retains explicit time, location and camera filters.
3. Disable the map between planning and submission, then simulate an unavailable version. Require a reviewed choice before continuing. A historical investigation retains the recorded version. A map-dependent prompt offers a usable alternative when disabled.

### R8f — Explain suggestions and version history

**Build.** Rework `web/map-generation.tsx`, `web/map-updates.tsx` and the editor around **Suggest once**, **Keep suggesting** and **Version history**. Show searchable coverage, estimated cost, status and evidence beside highlighted arrows. Keep suggestions separate from accepted changes. Add version comparison, restore into draft, fit-to-view, camera finder, neighbour focus and list navigation.

**Local implementation.** The one-time check reviews indexed coverage, a sampled clip for each ready camera, the time and storage estimate, and progress. Rolling suggestions show their most recent check and retain a completed report when paused for the same cameras. Both workflows open evidence beside the camera map. Operators can reverse a proposed direction, accept it into the draft, reject it or protect a manual camera pair. Migration 0027 adds durable manual protection and the last automatic check time. Duplicate proposals share a queue entry. A corrected direction starts without inferred travel times. Draft acceptance and revision restore require a separate publish action and leave the search preference pinned.

Version history previews a revision and compares its connections and camera positions with another revision. Latest and Used for search are separate badges. Restoring with unsaved edits asks for confirmation and supports undo and redo. Camera names include their locations when names repeat.

**Local checks.** Isolated SCOUT footage exercised zero, one and multiple ready cameras, missing coverage, cancellation, a completed check without usable suggestions, and automatic check and pause. The API retained a completed report and repeated reject and protect requests recorded each decision once. A synthetic transition with two real SCOUT evidence links tested the positive review workflow in the browser. The browser verified footage playback, a protected link, direction correction, draft acceptance, rejection, and that publishing and search activation stayed unchanged. It also verified comparison, cancelled and accepted restore, undo and redo, arrows, trackpad zoom, camera finder, list navigation, neighbour focus, and the narrow empty-map layout.

**Acceptance tests**

1. Exercise zero, one and multiple ready cameras, partial coverage, cancellation and no useful suggestions. A one-time run never enables automatic updates. Turning updates off retains accepted edits.
2. Inspect supporting footage, correct a direction, accept, reject and protect a link. Repeated evidence does not overwrite protected links, duplicate decisions, publish changes or switch the active search version.
3. Verify the empty state has no fictitious revision zero. Compare and restore an older version with unsaved edits. Cancel safely, then restore into a draft. Check distinct latest and active labels, arrows, trackpad zoom, keyboard list and undo/redo.

### R8g — Review and export a locked person's journey

**Local implementation.** Locking a result opens a review with a persistent reference and a selected clip. The reference and accepted sightings form the numbered route. Possible and rejected sightings have separate layers. Selecting a marker, timeline entry or previous/next button changes the selected footage. The site editor and its search preference are independent of review. Use the investigation scope to check coverage before looking for more sightings. Saved reviews retain camera labels and location where available. A missing image or clip leaves the timeline accessible.

**Local checks.** The [R8g browser rehearsal](../../scripts/processing/journey_review_browser.py) used existing indexed SCOUT clips on an isolated site. It exercised repeated visits at a camera, a second camera, an unassigned location, partial coverage, pinned and disabled maps, route fitting and navigation. It verified playback, decision undo after a Storage detour, returning to results, changing the reference, saving and reopening through History. A 390-pixel view exercised single-visit fallback, a simulated missing clip and successful retry. The report check compared time zone, review status, gaps, order, locations and reference labels, verified PNG and PDF downloads and compared the published map and search preference before and after. This checks the operator workflow only. Candidate decisions in the rehearsal are test inputs.

**Build.** Update `web/journey-review.tsx`, `web/person-map.tsx` and `web/journey-export.tsx`. Keep the reference visible, distinguish a comparison from verified identity and synchronize numbered map visits, timeline and clips. Separate reviewed sightings from suggestions. Provide previous/next, fit route, change reference, accept, reject, undo, save, export and return to results.

**Acceptance tests**

1. Lock a result, visit the same camera twice at different times, select a marker and a timeline entry, then play the corresponding clips. Confirm chronological numbering and matching timestamps across views, including narrow screens.
2. Accept and reject candidates, switch to Storage, return, undo and save. Reopen from History and compare decisions. Test one sighting, absent map, disabled map, unknown location, missing clip and partially indexed time. The timeline remains usable and gaps are visible.
3. Export PNG and PDF. Compare labels, time zone, selected scope, visit order, gaps and review status with the saved review. Exclude unreviewed candidates by default and verify the site map is unchanged.

### R8h — Validate the complete operator workflow

**R8h-local accepted · 28 December 2026.** [Local rehearsal results and operator corrections](../../archive/project-history/architecture/operator_rehearsal.md) record the eight-camera runs, simulated 22-channel checks and the four tasks that required assistance. The guided lock and print flow passed browser and A4 print-layout checks. The owner confirmed the operator completed the revised flow independently.

**Local gate.** Use real Sequence 1 playback and an isolated 22-channel interface fixture with IDs 0, 2 and 5–24. Clearly label simulated data. Do not infer throughput or synchronization from duplicated footage.

1. Test pages of 8, 8 and 6, shared clock, late starts, location filters and selection across pages. Compare the exact ID sets for page, filtered and all-camera actions. Confirm hidden cameras remain eligible for indexing and search.
2. Repeat [R7e](../../archive/project-history/architecture/scout_showcase_rehearsal.md) on the revised UI with map use off and on. Include a tab detour, pause/resume, partial readiness, version change, journey correction, export and History replay. Verify zero search-triggered jobs and no missing selections. Compare local response times with the recorded baseline.
3. Ask a first-time operator to connect a test folder, explain what is searchable, pause one camera, identify the active map, find the storage limit and export a reviewed journey without coaching. Record where help was needed. Retest blocked tasks before local acceptance.

**Full gate.** Request the verified 22 Sequence 2 MP4s, conversion manifest and timestamp sidecars only for this run. Reuse full R7 acquisition and measurements. Keep the [data partitions](../guides/scout_dataset_split.md) unchanged.

1. Verify each source, time span, alignment and gap against the manifest. Investigate the [previous clock discrepancies](../../archive/project-history/architecture/scout_showcase_rehearsal.md). Require every expected channel to be accounted for and every missing interval explained. A simulated substitute cannot close this gate.
2. On a dedicated installation, record cold indexing time, first searchable interval, throughput, peak CPU, memory, disk, database and preview growth. Interrupt and resume work. Verify no duplicate results, lost progress, unexplained exclusions or breached disk reserve. Compare with [R7c](../../archive/project-history/architecture/scout_indexing_capacity.md) and replace projections with measurements.
3. Measure first visible results during backlog and after completion separately. Repeat the R7 warm benchmark with at least 30 representative prompts. Report median and p95, hardware, model, map setting and coverage. Proposed warm target is p95 below five seconds. Record any miss and investigate before claiming the target. Confirm zero video jobs attributable to searches.
4. Check coverage of all eligible camera pairs, up to 231 unordered pairs, and review conflicting suggestions. Export a crowded journey and reopen it after restart. Record the actual number of simultaneous previews tested. A 22-camera archive test does not qualify 22 concurrent video decoders or continuous building-scale service.

**Handoff.** R8h-local unlocks R9a. Carry the operator findings and timing baseline into R9. Include camera preferences, pauses, draft and active map versions, rebuild recovery and retained journey references in M16 backup and restore tests.

## R9 — First-time use and image search

Follow the [R9 implementation plan](../../archive/project-history/architecture/operator_ui_revision_plan.md). R9a–R9c add indexed image and combined search. R9d–R9g simplify Setup, map tools, Storage and investigation workflows. R9h repeats the integrated rehearsal and first-time operator checks. Record results before starting M16.

## R10 — Operator experience and investigation workflows

Follow the [R10 implementation plan](../../archive/project-history/architecture/operator_experience_revision_plan.md) for EDIT-028 through EDIT-040. Record R10k and R9h separately on the same local build after R11h.

## R11 — Operator reliability and Search correctness

Follow the [R11 implementation plan](../../archive/project-history/architecture/search_and_workflow_revision_plan.md) for EDIT-041 through EDIT-058. R11a (`d571d4f`) through initial R11h (`fcd2388`, H1/H3 complete with owner-verified 200% zoom) are committed; the R11h H2 corrective closure is implemented & regression-checked on isolated `0030` (`5178`/`test_r11a_qa`, uncommitted for owner review — see [search_and_operator_regression_report.md](../../archive/project-history/reports/search_and_operator_regression_report.md)). The final H2 review confirmed 67 distinct standalone retrievals including 15 approved reductions. Include paused-frame latency under load in H4/H5. Track the primary `0029` upgrade separately. See the [release tracker](FINAL_RELEASE_IMPLEMENTATION_PLAN.md) for the current checkpoint.

## M16 — Installation, access and recovery

**F3 after M17b and final review - Windows, macOS and Linux installers.** See the [wizard, startup, upgrade and uninstall acceptance criteria](FINAL_RELEASE_IMPLEMENTATION_PLAN.md#cross-platform-installer-acceptance).

Start on `projectV3` after R9h and R10k pass locally and [Git handoff G1-G4](FINAL_RELEASE_IMPLEMENTATION_PLAN.md#git-handoff-before-m16) is complete. Include the local photo encoder, temporary reference expiry, sign-out, site isolation and History replay after restore in release checks. Complete the [R9 release checks](../../archive/project-history/architecture/operator_ui_revision_plan.md#release-checks) and [R10 full-site checks](../../archive/project-history/architecture/operator_experience_revision_plan.md) and repeat the [R11 regression checks](../../archive/project-history/architecture/search_and_workflow_revision_plan.md#r11h--repeat-the-audit-and-prepare-acceptance) alongside full R7 and R8h-full before sign-off.

Package the supported local deployment with pinned dependencies, model files, database upgrades, worker startup, source access checks and health diagnostics. Exercise first-run setup and upgrades separately. Enforce permissions for setup, searches, map publication, storage changes and export in both UI and API. Protect worker access. Record consequential actions.

Demonstrate offline startup with required files already installed, an interrupted job, a disconnected share, low disk space, backup restoration and rollback. Include graph layouts, review decisions, configuration, database and retained evidence in the recovery procedure. Reconcile external recordings after restore. Document supported folder formats and the limits of vendor web access.

**Local candidate evidence.** A second operator can install on a clean machine, configure a site, complete an investigation, recover from an interruption and restore a backup using the written guide. Verify that unauthorized actions are refused by the API. Record full-site acceptance separately under the [handover plan](#when-the-drive-is-available).

## M17 — Fine-tuning, controlled evaluation and release decision

### M17a — Fine-tune and integrate CLIP-ReID

Begin after M16 sign-off and R14a baseline measurements. Follow the [V2 CLIP-ReID fine-tuning guide](../guides/scout_clipreid_training_plan.md) to build the primary package from the local Sequence 1 crop archives and fixed validation set. Verify the manifests and identity boundaries before training. Fine-tune the appearance encoder on training crops, choose the checkpoint on validation data and verify that it reloads in the application. Register it as a distinct model version and retain the base encoder for comparison and rollback.

Schedule appearance re-indexing and recompute dependent associations under the new model version before evaluating it. Reuse compatible tracking and semantic data. Verify that the tuned encoder can run the investigation and export workflow. Freeze the base and tuned configurations and the scoring protocol before opening the held-out test partition.

### M17b — Final evaluation and release decision

After the R19 freeze, apply the [pre-registered evaluation protocol](../guides/FINAL_PRODUCT_FEATURES.md#m17-data-calibration-and-release-gates). Record the build, hardware, model fingerprints, data manifest, graph revision, cache state and all failures.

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
| Indexing | Automatically prepare eligible recordings after connection. Keep fixed demo ranges and advanced scheduling available. Qualify continuous throughput separately. |
| Searchable retention | Start with a seven-day pilot, subject to measured capacity and the site requirement. |
| Camera clock | Start at the earliest covered instant in the selection, showing gaps for late feeds. |
| Generated graph | Automatic suggestions off initially. When enabled, submit changes for review. Saving, publishing and enabling a pinned map for search remain separate. |
| Person lock | Keep active for the browser session. Retain saved review metadata for 30 days. Images and recordings follow their existing storage policies. |
| Export | PNG map and PDF report first. Additional CSV, JSON and images are optional proposals. |

At each increment, provide a running browser link, a short operator walkthrough, changes since the prior build, measured checks and unresolved issues. Update the revision log and milestone tracker with evidence. Keep migrations additive and rehearse rollback on a copy. Pause a failing optional feature without losing the working manual investigation flow.

**Next step.** Follow the resume table in the [release tracker](FINAL_RELEASE_IMPLEMENTATION_PLAN.md) and the combined H4/H5 acceptance record in [LOCAL_RELEASE_ACCEPTANCE.md](LOCAL_RELEASE_ACCEPTANCE.md).

### R7b local playback evidence

Edge at localhost port 5177 opened the registered SCOUT Sequence 1 eight-camera site. All eight players advanced at 4.62–4.64 seconds. The middle seek buffered beyond 2.8 seconds. A repeat waiting for decoded frames showed all eight advancing at 607.41–607.56 seconds after seeking to 598 seconds and at 1195.98 seconds after seeking to 1190 seconds.

Sequence 2 cameras 0 and 2 shared 1,200 frames. Camera 0 minus camera 2 ranged from −448 to +451 ms with a median of −2 ms. Nine frames exceeded 250 ms and the largest difference occurred at frame 11594. Retain the clock review flag pending visual confirmation. Use Sequence 1 for local capacity measurements.

### R7d local API run

Run from the repository root with the preview API and text worker active.

~~~powershell
.venv-main/Scripts/python.exe -m scripts.processing.indexed_search_benchmark 1c239d67-8175-4d63-a8c0-9b4db5de2f4a "a person wearing a jacket" "a person wearing a red shirt" "a person carrying a backpack" --review
~~~

The optional review writes a synthetic rejection to a new investigation for each successful search. Treat this as workflow evidence only. The December 25 interval from 12:55 to 12:57 Asia/Kolkata covered all eight cameras. Jacket and red shirt searches returned 20 results each in 1.063 and 1.985 seconds including planning. JPEG downloads finished at 1.141 and 2.063 seconds. Both returned 30 candidates across six additional cameras. Saved reviews reopened with identical content and stale edits returned HTTP 409. Site feature work held at 96 rows and 61 cumulative attempts across the run. Backpack requests returned the planner's object detector limitation.

### R7d local browser and investigation results

Local validation completed on the preview site. Run `python -m scripts.processing.indexed_archive_browser` with Playwright and Edge installed, the web preview on 5177 and the text worker active. The script creates search history entries and saves timings and first-result screenshots under a dated artifacts/r7d directory. Allow one warm-up, then measure from the search click through first-image decoding and two animation callbacks. Planning and operator review precede the timer.

Each of 30 searches returned 20 results. Median time was 2.112 seconds and nearest-rank p95 was 4.699 seconds, within the proposed five-second target. The site kept 96 feature jobs and 61 cumulative attempts throughout the browser and journey checks. This sample covers clothing prompts in one two-minute window. Repeat with broader prompts during showcase rehearsal.

| Colour | Shirt (s) | Jacket | Hoodie | Sweater | Coat |
|---|---:|---:|---:|---:|---:|
| Red | 2.267 | 2.621 | 5.065 | 3.165 | 1.914 |
| Blue | 1.963 | 2.066 | 2.689 | 1.588 | 2.765 |
| Black | 3.145 | 2.794 | 3.387 | 4.699 | 1.256 |
| White | 3.089 | 2.041 | 1.877 | 1.111 | 2.100 |
| Green | 2.300 | 1.912 | 2.123 | 2.265 | 1.990 |
| Yellow | 1.344 | 2.410 | 1.454 | 1.089 | 1.454 |

Visual review of the 30 top crops found repeated results across garment types. All five green prompts returned the same green upper garment. Several blue prompts highlighted a blue backpack, and white prompts often matched light trousers. None of the five yellow results clearly showed the requested yellow garment. Treat garment and colour as retrieval cues requiring operator review. Labelled evaluation belongs to M17.

In Edge, the red shirt investigation locked Camera 1 at 12:56:07 IST. A trial acceptance added Camera 2 at 12:56:08 and a rejection excluded another suggestion. The saved timeline and PNG showed exactly these two visits in order. The PDF map matched the PNG pixel for pixel. Its coverage page showed 120 seconds indexed and zero missing for each camera. The trial decisions exercise export behaviour only. Exclude them from identity evaluation.

The preview used published revision 0. Replaying the same 30 candidates with rank_reference and a temporary directed Camera 1 to Camera 2 edge (low uncertainty, 30/45/60 second travel bounds) changed the first candidate from rank 1 at 0.9574 to rank 30 at 0.8721 with travel_prior and timing enabled. This checks scoring sensitivity. Validate real travel times and ranking accuracy against independently reviewed routes before drawing conclusions about the site.
