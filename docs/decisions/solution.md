# PersonReId decision | Pre-index once, search the saved index

**Decision for the revised V2 plan, 26 December 2026.** Use pre-indexing exclusively for person search. Prepare a fixed archive for the showcase. Continuously index finalized recordings for a building. A search can encode a new prompt, rank stored observations and retrieve evidence. **A search must create zero video-processing jobs**, even when the requested dates are incomplete.

This supersedes the on-demand fallback suggested in the [initial study](../architecture/SINGLE_SERVER_CAPACITY_STUDY.md), the [R6 decision](../../archive/project-history/reports/single_server_capacity_decision.md) and the accompanying review. The seven-day window below is a proposed pilot size. The product decision is pre-indexing. The storage duration and supported camera count depend on measurements.

**We can proceed with the offline demo.** Its cost is paid before the presentation. A single analysis server is a reasonable architecture for a building if it can keep up with intake, expiry and queries simultaneously. The supplied kit identifies changes and provides experiments. Continuous 24-camera capacity remains unverified. This document records the design and verification work. The runtime still permits on-demand jobs.

## 1. What the operator will experience

Suppose the recorder has 30 days of video, the index retains seven days, and the last fully indexed time at the entrance is 13:55. At 14:00 the operator searches for “a person wearing a jacket at the entrance between 13:30 and 14:00.”

1. Show the site time zone, cameras and **searchable coverage**. Offer to search 13:30–13:55 immediately. Label the final five minutes pending. Calculate this separately for each camera and show interior gaps too.
2. Encode the words once with the compatible text model. Rank saved clothing vectors, group views of the same camera track and show the best observations. Opening a match reads the corresponding evidence and original recording.
3. When the operator selects a person, compare their saved appearance descriptor across the requested indexed cameras and time. Use the camera map and travel times to prioritize plausible continuations. Show uncertain links for review. Avoid treating two similar jackets as proof of identity.
4. If the operator asks for footage from 15 days ago, explain that it lies outside the searchable window. Offer original playback if the recorder still has it. Only a separately authorized change to the indexing schedule can enlarge coverage. A prompt, follow-up, History replay or journey expansion cannot trigger ingestion.

If the building requires all 30 days searchable, provision **30 days of features** from the start. With on-demand processing removed, a seven-day index gives seven searchable days even when the recorder retains a month.

## 2. Verified local findings that affect the rollout

I checked the kit against a working tree based on commit `91d82ff`. Its README targets `66a6e9f`. The checks below used the local preview and read-only queries.

| Check | Result | Action |
|---|---|---|
| Existing jacket search, request `5220e50d-4523-451c-bc3f-8b31b6d6f20c` | Persisted state cancelled, zero active links. Seven of 24 segments passed all three stages. 1,931 of 5,848 requested camera-seconds were current and complete. | Keep the cancellation. Use a new scheduled test to measure full throughput. |
| Kit audit with host root `artifacts` | All 3,393 distinct referenced JPEGs decoded, totaling 10,264,508 logical bytes. | Preserve these files. Decoding alone does not verify the correct person or timestamp. |
| Same audit with `artifacts/r0-preview/artifacts` | All 3,393 returned file-not-found errors. Docker inspection confirmed the nested preview mount at `/app/artifacts/v2_media`. | Resolve the mount mismatch before preparing a larger archive. |
| Worker patch | `git apply --check archive/project-history/decisions/capacity-study-kit/worker.patch` failed at the worker main loop, hunk near original line 420. The current loop includes archive probes. | Port the two changes manually in an isolated checkout. Preserve probe handling. The supplied patch was not applied. |
| Capacity calculator | At 24 cameras, 7 days, 128 MiB per camera-hour, 100 GiB extra and 25% free, the result was 805.33 GiB usable. | Treat the rate and overhead as sizing inputs. The calculator does not benchmark hardware. |

**First repair.** The [native worker](../../scripts/processing/archive_worker.py) resolves crops relative to its working directory. The preview API has a nested mount that shadows the worker's directory. Give both a single explicit, preview-specific writable media root. Inventory both trees by relative locator and checksum, copy verified missing items into the isolated destination, retain both originals and quarantine conflicting names. Configure worker reads and writes, API responses, accounting and cleanup against that same destination. Never expose another site's data to preview cleanup. Re-run the audit, open actual result images through the API, compare source timestamps and repeat after restart. Accept zero unexplained missing, incorrect or overwritten files.

## 3. One-server design

```text
Recorder / authorized archive (originals stay here)
    -> discover closed files and validate camera, time and revision
    -> schedule each uncovered segment once
    -> decode, detect people, track within each camera
    -> select representative views
         -> appearance vectors for person-to-person matching
         -> semantic vectors for text-to-person matching
    -> commit verified metadata, vector references and evidence
    -> publish searchable coverage

Operator -> text encoder -> filtered index lookup -> ranked tracks
         -> selected person's appearance search -> topology review -> playback
```

Use the existing [M12 scheduler](../../archive/project-history/architecture/continuous_archive_indexing.md), [PostgreSQL and pgvector](ADRs/0002-postgresql-pgvector.md) and managed media volume. A dedicated vector server introduces another copy and synchronization work. Reconsider it only if the measured query requirements exceed this design. An existing recorder may be a separate appliance. If the analysis server must also hold recordings, add the raw storage and reserve recording bandwidth first.

### Indexing and publication

- Register finalized recordings through discovery and import. A folder mount alone does not assign cameras or trustworthy times. Track the last scanned time separately from fully searchable intervals. Reconcile late files, overlaps, replaced revisions, clock changes and outages.
- Use fixed start and end schedules per camera for an archive. Use ongoing continuous schedules for incoming video. Recheck late imports after a fixed schedule closes. Reuse matching camera, recording revision, interval, sampling, model and pipeline fingerprints. Keep ingestion resumable and independent of open browser sessions.
- Keep ordered tracker state per camera. Start with the existing nominal 2 FPS and up to three selected views per track. Store track times, camera, frame offsets, quality, source revision, model identity and selected evidence. A track is one local sighting. One person may create many tracks.
- Keep the 1,280-dimensional appearance vectors and 512-dimensional semantic vectors separate. At float32 precision their raw payloads are 5,120 and 2,048 bytes each. Compute similarity when a query needs it. Storing all pairs for one million tracks would require about 500 billion scores, roughly 2 TB at four bytes each before identifiers.
- Stage inserts in batches, validate expected ownership, model, dimensions, norms and complete sets, then commit under the current worker lease. Reject stale attempts and duplicate or foreign IDs. Make retries idempotent. Preserve successful empty segments.
- Publish the union of current intervals with matching committed tracking, semantic and appearance work. Clip to the requested interval per camera. Version it as a searchable snapshot. Distinguish pending, failed, unavailable, expired, empty and unusable descriptors. A missing thumbnail is an evidence problem even if ranking succeeds. Never present missing coverage as “no person found.”

### Enforce the decision in the backend

The current [submission path](../../app/api/on_demand.py) can enqueue missing work. The [results path](../../app/api/archive_search.py) can wait for outstanding work. Adding schedules alone still permits those behaviors.

1. Give ingestion exclusive responsibility for creating feature jobs. Keep the existing queue internally for schedules, retries and controlled archive preparation. Enforce the restriction server-side across search, scope changes, follow-ups, History and journey requests.
2. During planning, intersect authorized camera/time coverage with the published snapshot. Report indexed and unavailable portions plus the reasons. If there is no indexed coverage, return that status immediately. For partial coverage require a deliberate choice to search the available portion.
3. At submission, recheck access, revisions, models and expiry. If coverage changed, refresh the proposal. Pin the approved snapshot with a bounded read lease. Use set-based membership lookup. Save the prompt, site time zone, scope, coverage and versions in History.
4. Replace new-processing estimates in Search with indexed coverage and freshness. Move preparation estimates and queue management to Setup or Storage. Show per-camera lag and worker health. Offer **Search indexed footage**. A replay must revalidate expired coverage.
5. Regression test a missing interval, a partial interval, a changed source, an expired snapshot and a fully indexed query. Compare feature-work IDs and job creation events before and after in an isolated fixture. All five paths must create zero feature jobs.

## 4. Make long video processing practical

Define **R** as unique, newly completed camera-seconds divided by elapsed wall seconds. Count each interval once after all required stages commit. Include decoding, queues, retries, writes and contention. Exclude previously indexed intervals from the numerator.

| Workload | Input or requirement | Implication |
|---|---:|---|
| Sequence 2 target | 24 × 20 minutes = 8 camera-hours | At R = 1, preparation takes eight hours. |
| 24 cameras recording continuously | 576 camera-hours per day | R = 24 only keeps pace. |
| Proposed pilot with 25% spare processing capacity relative to arrivals | R ≥ 30 | Process 30 camera-hours per hour in a saturated test. |
| Two-hour outage at 24 cameras | 48 camera-hours queued | At R = 30, catch-up takes 48 / (30 − 24) = 8 hours. Four-hour recovery requires R ≥ 36. |
| Existing 30-day archive plus live intake | 17,280 camera-hours initially | At R = 30, a frozen archive needs 576 hours offline. With live intake, only six camera-hours per hour remain for historical work. A fixed backlog takes 120 days if sources survive. |

**For a new building, start with the newest material and live intake.** Grow the rolling window forward and show the actual historical boundary. A recorder can overwrite older footage before backfill reaches it. If the full existing month must be searchable on opening day, negotiate an earlier preparation period, temporary offline compute or an approved retained copy. For a rolling window, retire obsolete backlog as it falls outside policy. The fixed-backlog example assumes every old interval must be preserved.

The [M11 measurements](../../archive/project-history/architecture/performance.md) include 0.62 camera-hours per worker-hour historically and 98.49 seconds for one 120-second Sequence 2 clip in a worker-only test. These imply about 12.9 and 6.6 hours respectively for the demo. Other estimates were 7.0 and 9.6 hours. Reserve a day plus rehearsal. None establishes a guaranteed duration. At 0.62, a 24-camera live feed needs roughly 39 times that throughput just to keep up.

### Optimization order

1. **Protect search latency.** The combined worker polls text between video jobs. The API waits up to 120 seconds. Port the kit's text-only and ingest roles, warm the text model and supervise both. Keep one API process while text handoff is in memory. Measure duplicate model memory. During a fully prepared demo keep ingestion idle and text encoding available.
2. **Batch appearance inference across tracks.** Current calls use batch size 16 within a track of at most three views. Flatten ordered views, batch across tracks, then restore the original grouping and descriptor calculation. For 1,549 views belonging to 736 eligible tracks, 97 batches of 16 would replace 736 calls if all views are eligible. This is an illustration of call reduction. Measure elapsed time and ranking accuracy separately.
3. **Benchmark hardware and decode together.** Compare a warm CPU baseline with one CUDA worker on identical busy and quiet clips. Test batch sizes 0, 16 and 32 after porting the patch. At R = 30 expect about 60 detector inputs and 39 selected images per second per encoder at the sampled density. A 25 FPS stream may require 750 frame advances per second per pass and nearly twice that with crop rereads. Measure decoding independently. Preserve timestamps, selection order and short visits when trying skipped-frame retrieval, hardware decode or a bounded crop buffer.
4. **Bound queues and database work.** Batch writes, limit memory and check simultaneous search latency. Keep recording discovery, tracking and both encoders observable independently. Changing sampling or crop selection requires new feature keys and accuracy tests. A GPU purchase alone gives no throughput guarantee.

If a server measures R = 12, support at most floor(12 / 1.25) = 9 comparable continuous cameras with this margin. Reduce cameras or scheduled hours, or increase processing capacity. Shortening retention saves disk but leaves the rate of new footage unchanged.

## 5. Keep storage bounded

For derived data, GiB = cameras × recorded hours per day × days × measured MiB per camera-hour / 1,024. For source video, decimal GB per day = cameras × average Mbps × 10.8 for continuous recording. Measure actual bitrate and activity by camera. The 64.3 MiB M11 reference already includes five database relations, their indexes and JPEGs. Avoid adding those vector and crop bytes twice.

| Scope | Derived at 64.3 MiB/hour | Derived at 128 MiB/hour | Original video at 4 Mbps |
|---|---:|---:|---:|
| 24 × 20 minutes | 0.50 GiB | 1 GiB | 14.4 GB |
| 24 × one day | 36.2 GiB | 72 GiB | 1.04 TB |
| 24 × seven days | 253 GiB | 504 GiB | 7.26 TB |
| 24 × 30 days | 1,085 GiB | 2,160 GiB | 31.10 TB |

**Pilot sizing.** At 128 MiB/hour, seven days plus an illustrative 100 GiB for other needs and 25% free requires (504 + 100) / 0.75 = 805.3 GiB usable. A dedicated 1 TB SSD is a trial candidate after measuring usable space. At 256 MiB/hour the same calculation gives 1,477 GiB. For a month at 128 MiB/hour with an illustrative 400 GiB extra, plan for 3,413 GiB usable, about 3.67 TB. Replace allowances with peak measured WAL, queues, temporary space, query indexes, migrations, protected evidence and recovery needs. Budget external backups separately. Verify redundancy, filesystem overhead and the physical Docker volume.

**Demo space.** The eight local MP4s totaled 14.918 GB. Three similar sets suggest about 44.75 GB, well above the 4 Mbps illustration. The earlier free-space readings were 34.3 GB on C: and 8.3 GB on D:. Recheck each destination. Prefer mounting an existing copy read-only or using an adequately sized external volume. Preserve original frames for evaluation.

### The bottleneck hidden by a vector-only estimate

At 1,549 selected images per 1,196 camera-seconds, 24 continuous cameras generate about **2.69 million JPEGs per day**. Once retention fills, roughly 31.1 files per second must expire at that density. The current [automatic cleanup](../../app/api/cache.py) drains up to 500 per pass with at least 300 seconds between passes, at most 144,000 per day for that loop. With one deletion per view, the backlog could grow by **2.54 million files daily** even after database expiry.

- **First**, continuously drain small claimed batches with bounded retries, per-item backoff, safe paths and idempotent deletes. Target at least 39 successful removals per second under load, then test catch-up after outages. Track oldest eligible age, counts, failed bytes and physical free space.
- **Then**, consolidate selected JPEGs into one immutable pack per completed tracking attempt. A manifest maps each view to offset, length, dimensions and source time. About 6,912 aligned five-minute packs per day replaces millions of individual files. JPEG payload remains. Verify before publication, support legacy files during migration and update both encoders, evidence delivery, cleanup and restore together.
- Maintain incremental per-attempt counters and reconcile in bounded background passes. Monitor managed payload, total PostgreSQL allocation, media blocks, free bytes and forecast separately. The existing 10 GiB default and 1 TiB managed-budget ceiling cannot enforce guaranteed rolling coverage. Explicitly check the configured policy and physical reserve before activation.
- Retire by recording time for the promised window. Protect active reads, paused investigations and saved evidence across the entire segment and its versions. Recheck under lock. Test stale subscriptions, concurrent reads and shared jobs before enabling destructive cleanup. Preserve reviewed evidence independently with provenance. Never delete source recordings through feature cleanup.
- If space runs low, pause optional historical preparation first, alert the operator and preserve recording capacity. Show the coverage gap if indexing must stop. PostgreSQL can reuse released pages internally. Track physical space directly.

## 6. Search millions of vectors efficiently

**Start with exact ranking for the demo.** At the sample density, eight camera-hours implies about 37,300 semantic vectors and 17,700 appearance descriptors. M11 ranked 74,800 repeated candidates in 338 ms p95 in an isolated SQL experiment. Browser latency includes prompt encoding, joins, grouping, evidence and transport.

1. Filter by authorized site, selected cameras, actual time, current source revision and compatible model. Rank eligible semantic views, select the best per local track with deterministic ties, then fetch appearance and evidence for shortlisted tracks. For a locked person, independently search all authorized appearance candidates in the approved scope. A continuation may lie outside the initial top 20.
2. Avoid rebuilding job links for each query. The supplied analysis estimates up to 1,056 statement executions for 96 cached segments and 6,048 row touches for one results call plus 20 images. Use a pinned manifest and one coalesced read lease. Keep polling read-only. Benchmark actual statements.
3. Keep the [20,000-segment guard](../../app/storage/scheduler.py). At 24 cameras there are about 6,912 aligned segments daily, 48,384 weekly and 207,360 monthly. Split by UTC day and actual segment count. Present one query to the user. Preserve site-local boundaries. Use a rebuildable day-partitioned search table if profiling warrants it.
4. For exact relevance ranking, combine all eligible views of each track under one owner, take the top K distinct tracks per slice with the same total ordering, then merge globally before topology association. Verify against an unsplit reference, including ties and midnight crossings. Test earliest/latest and journey logic separately.
5. A week could reach 18.8 million semantic vectors. If exact search misses the target, compare pgvector HNSW and IVFFlat on a separate projection. Filter consistently, request candidates by ascending distance, try 100, 300 and 1,000 views for 20 results, re-score at full precision and widen if distinct tracks run short. Compare distinct-track Recall@20, labelled relevance, memory, build time and insert latency against exact search. Keep exact fallback over stored vectors.

## 7. Implementation order and acceptance

| Order | Deliverable | Pass condition |
|---|---|---|
| 1 | Repair media paths and baseline on Sequence 1 | Verified JPEGs and playback after restart, known coverage, source files preserved. |
| 2 | Fixed pre-index schedules and indexed-only search | Test interruption, resume, late arrivals and missing footage. Zero search-triggered feature jobs across every entry point. |
| 3 | Text isolation and batch experiments | Compare identical frames, descriptors, norms, similarities, labelled text Recall@20, appearance rank-1, missed short visits, ID switches and journey recall. Keep baseline until regressions are understood. |
| 4 | Prepare Sequence 2 offline | Verify actual roster, synchronization and available durations. Use fixed schedules. For 24 aligned 20-minute recordings expect about 96 segments and 288 jobs. Reconcile boundary segments and gaps. Verify all available intervals and evidence, then back up and restart. |
| 5 | Rehearse the presentation | Run at least 30 unseen supported warm prompts across varied scopes. Proposed target p95 under five seconds to first visible page. Report cold startup and timeouts separately. Confirm zero new video jobs. |
| 6 | R6 retention, cleanup and broad retrieval | Demonstrate stable deletion backlog, protected evidence, accurate accounting, restart recovery and ranking parity across a seven-day test. |
| 7 | Qualify a building server | Saturated replay at R ≥ 30, then 72 hours of live intake with queries, playback and pre-aged expiry. Measure lag per camera, recover from outage and restore from backup. Publish the supported camera count and retention limit. |

The demo can proceed after steps 1–5. A live 24-camera commitment depends on steps 6–7. One server also has a single failure point. If search must survive host failure, provide independent recovery capacity.

### Using the supplied kit

Run from the repository root in PowerShell. These commands reproduce the sizing scenario and the two local evidence checks. The cancelled request is useful for diagnosis only.

```powershell
$kit = '.\archive\project-history\decisions\capacity-study-kit'
$python = '.\.venv-worker\Scripts\python.exe'
$requestId = '5220e50d-4523-451c-bc3f-8b31b6d6f20c'
& $python -B "$kit\capacity.py" --rate 30 --days 7 --mib 128 --extra 100
& $python -B "$kit\audit.py" personreid-local-postgres-1 $requestId --artifacts .\artifacts
& $python -B "$kit\audit.py" personreid-local-postgres-1 $requestId --artifacts .\artifacts\r0-preview\artifacts
git apply --check "$kit\worker.patch"
```

Use [capacity.py](../../archive/project-history/decisions/capacity-study-kit/capacity.py) with the actual source directory and volume options for file inventory. Its scenario inputs are independent of the inventory. [audit.py](../../archive/project-history/decisions/capacity-study-kit/audit.py) requires a request UUID and loads locators into memory. Use bounded requests. After porting the [worker changes](../../archive/project-history/decisions/capacity-study-kit/worker.patch), run [synthetic tests](../../archive/project-history/decisions/capacity-study-kit/test_kit.py) and [batch comparisons](../../archive/project-history/decisions/capacity-study-kit/compare_batches.py) on real clips in isolation. The [kit instructions](../../archive/project-history/decisions/capacity-study-kit/README.md) describe role settings for the patched worker. The stock worker does not implement those settings. Use the scheduler for long ingest runs because the search benchmark has a 1,800-second timeout.
