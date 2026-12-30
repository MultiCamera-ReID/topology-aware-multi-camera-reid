# Open issue | Can one server index and search a 24-camera archive?

**Priority: high. Decision required before promising continuous indexing or buying hardware.**
Study date: 26 December 2026. Applies to the revised V2 plan, especially R5 evidence retention and R6 storage and indexing. This document proposes a design. The current preview still uses on-demand workers. No retention settings, recordings, databases or running jobs were changed for this study.

## 1. Decision in plain language

For the Sequence 2 showcase, prepare the full searchable index once, verify it, and run the presentation against the saved results of processing. Keep new prompts possible. For a building, give the recorder responsibility for storing video and let PersonReId maintain a smaller, rolling search index on the analysis server. Offer on-demand work for gaps and older recordings. Make both modes use the same saved features.

One physical server can host the queue, database, search API, UI and inference worker if it passes three independent tests:

1. **Capacity:** enough usable space on each actual disk for the retention period, working files, database maintenance and recovery.
2. **Throughput:** process incoming video faster than it arrives, including busy scenes and after outages.
3. **Responsiveness:** answer indexed queries while ingestion, cleanup and playback are active.

The current laptop is suitable for a controlled offline experiment. The evidence does not support a continuous 24-camera service on it. Buying a larger disk alone leaves the processing backlog. Faster inference alone leaves unbounded storage growth. A single host is also a single point of failure. A deployment requiring uninterrupted search during host failure needs another recovery system.

## 2. What the current application actually does

- Discovery catalogues recording paths, revisions, camera identities and times. Registration alone does not make a person searchable. The preview reads footage through the read-only archive mount described in [R2](../../archive/project-history/architecture/camera_wall.md).
- Planning finds overlapping segments and estimates reusable, shared and new work. A narrow interval can touch a longer processing segment. Submission schedules jobs. The separately started [archive worker](../../scripts/processing/archive_worker.py) claims them. Serving the UI and API alone cannot drain this queue.
- Tracking samples at 2 FPS in this worker and produces camera-local tracklets, observations and selected crops. A tracklet is one appearance within a camera. A person can produce many tracklets and can appear on several cameras. Vector counts depend on activity, crowding, fragmentation and crop selection.
- Appearance extraction produces descriptors for usable tracks. Semantic extraction produces descriptors for selected media, supporting clothing text queries. The [schema](../../alembic/versions/0007_archive_features.py) uses 1,280 and 512 dimensions respectively. The two spaces serve different queries. Never compare their raw vectors directly.
- [Archive search](../../app/api/archive_search.py) ranks compatible candidates using PostgreSQL vector operations. [Cache policy](../../app/api/cache.py) accounts for vector and crop bytes, uses access age and budgets, and handles crop expiry separately. The API currently caps a site budget at 1 TiB. That setting cannot guarantee free disk space or a fixed number of days of searchable coverage.
- A completed feature job is different from a confirmed identification. Matching produces candidates requiring review. A track without a usable descriptor, a missing file and a genuine empty interval need distinct indicators.

## 3. Local evidence and its limitations

Read-only measurements from the eight-camera Sequence 1 MP4 preview and [M11 measurements](../../archive/project-history/architecture/performance.md). The M11 host had 16 logical CPUs, 15.7 GiB RAM and no CUDA. Use the timings as local references only.

| Observation | Meaning |
|---|---|
| Eight preview MP4 files total 14,917,539,852 bytes | About 14.92 GB for this local source. Sequence 2 encoding and actual lengths are unknown. |
| C: free 34,335,125,504 bytes and D: free 8,264,900,608 bytes at inspection | About 34.3 and 8.3 GB. The host project is on D:, the source junction points to C:. Determine Docker's physical database volume location separately. Never add free space on different drives as if interchangeable. |
| Jacket request, 12:42:49 to 12:55:00, eight cameras | 731 seconds each, 5,848 camera-seconds requested. 24 segments averaging 298.6 seconds each, about 7,166 camera-seconds of processing. Segment boundaries add roughly 23% here. |
| First completed attempts sampled while running | Tracking 100.9 s mean (4), appearance 79.6 s (4), semantic 82.2 s (3). Incomplete attempts excluded. Early segments are biased and the samples are unpaired. |
| Subsequent snapshot of four finished segments | 748 tracking outputs, 736 appearance and 1,549 semantic outputs. About 19.9 camera-minutes. These are outputs, not unique people. |
| M11 eight one-minute segments | 6,955,008 database bytes across five feature relations including indexes, plus 2,029,015 JPEG bytes. About 64.3 MiB per camera-hour. Excludes source, queue tables, WAL and backups. |
| M11 five cached queries | Median 3.314 s; slowest 5.446 s. All 24 feature jobs reused. Small partially covered scope. No evidence yet for month-wide interactive latency. |

**Open media integrity check.** The current site reported 1,549 media rows. Host directory enumeration did not establish a matching set of files for that site. Check the live deployment's effective mounts, configured storage root and exact database locators against API-served JPEGs before relying on them. Check inside the container and on Windows. Count distinct referenced files, missing files, unreferenced files and allocated bytes separately. Do not delete apparent orphans while jobs are writing. A row count cannot establish that evidence can be opened.

The earlier five-minute stall occurred while all 72 jobs were pending and the worker was offline. After starting it, the first job finished. A lease means a claim, not proof of continuing progress. Monitor heartbeats, last successful completion, actual processed seconds and failed attempts. Do not include offline queue delay in model benchmarks.

## 4. How long will Sequence 2 take?

Assumption supplied for planning: 24 cameras x 20 minutes = 480 camera-minutes = **8 camera-hours**, played over 20 minutes of wall time. Confirm the actual camera roster, offsets, gaps, duration, frame rate and bitrate from files before committing to the presentation. At two samples per second there are about 57,600 detector inputs before padding. Decoding may still traverse intervening frames.

| Method | Estimated offline time for eight camera-hours |
|---|---:|
| Earlier UI reference, 2.4 worker-hours for 24 segments scaled to 96 | 9.6 h |
| Early measured stage means, 96 x (100.9 + 79.6 + 82.2) seconds | 7.0 h |
| Historical M11 throughput, 8 / 0.62 | 12.9 h |

These are scenarios, not a confidence interval. The earlier 12-hour estimate used requested minutes and included boundary overhead. Exactly aligned five-minute segments give 96 segments and 288 jobs. If each file crosses five buckets, expect 120 segments and 360 jobs, with partial buckets. Use the actual plan. Different person density, model loading, storage contention, errors and thermal throttling can move runtime outside this range. Reserve a full day plus a separate rehearsal. Never start a fresh full ingest during the presentation.

## 5. Size the original recordings first

Use decimal GB and TB for disk planning. One GiB = 1,073,741,824 bytes. For continuous recording, GB/day = cameras x mean megabits per second x 10.8. For variable bitrate use measured files from representative days including night, rain and movement. Include audio, containers and recorder overhead when measuring. For event recording use actual recorded seconds.

| Mean per camera | 24 x 20 min | 24 x 24 h | 24 x 30 days |
|---|---:|---:|---:|
| 2 Mbps | 7.2 GB | 518.4 GB | 15.55 TB |
| 4 Mbps | 14.4 GB | 1.037 TB | 31.10 TB |
| 8 Mbps | 28.8 GB | 2.074 TB | 62.21 TB |

At 4 Mbps a second raw archive would cost about 31 TB per month of retained history. Prefer read-only access to the recorder. If the same server must also record video, include that 31 TB in its usable capacity, isolate recording I/O and protect recording service first. At 96 Mbps aggregate, continuous source reads average 12 MB/s before overhead. Bursty backfill, seeking and simultaneous operators can multiply that. Measure recorder export limits and use rate limits. Web playback access alone may require a vendor connector or authorised export. If only exported files are accessible, index those files and display their boundaries.

A frame dataset, conversion scratch space and MP4 copies may coexist during preparation. Preserve original training and evaluation frames. Never assume video compression preserves the original pixels. Avoid copying the full dataset into Docker images, database blobs or a second upload directory.

## 6. Size the searchable data independently

For float32, payload bytes = 4 x dimensions per vector. Allow separately for headers, rows, indexes, page fill, external TOAST storage, metadata and transaction logs. The current sample gives:

- 736 x 5,120 + 1,549 x 2,048 = 6,941,952 raw vector bytes across four segments. Normalized to about 20 MiB per camera-hour assuming 1,196 seconds. At the same density, about 167 MB for the demo and 361 GB for 30 days of 24 cameras, before any other storage. Recalculate from actual joined counts.
- The M11 all-feature rate includes vectors and crops. Do not add raw vectors again. Use it as a separate baseline. A file with 2,700 logical bytes may consume a full allocation unit and directory metadata. Measure physical usage too.

| Feature growth scenario | Eight-hour demo | One day, 24 cameras | Seven days | Thirty days |
|---|---:|---:|---:|---:|
| 32 MiB/camera-hour | 0.25 GiB | 18 GiB | 126 GiB | 540 GiB |
| 64.3 MiB/camera-hour, M11 reference | 0.50 GiB | 36.2 GiB | 253 GiB | 1,085 GiB |
| 128 MiB/camera-hour | 1 GiB | 72 GiB | 504 GiB | 2,160 GiB |
| 256 MiB/camera-hour, stress scenario | 2 GiB | 144 GiB | 1,008 GiB | 4,320 GiB |

Formula: MiB per camera-hour x camera count x hours/day x days / 1,024. These estimates assume 100% coverage. Model changes can temporarily duplicate features. For each camera measure quiet, typical and peak periods. A station entrance can produce many times the tracks of a corridor. Use the sum of per-camera daily measurements and a busy-day sensitivity case.

**Practical example.** Seven days at the reference rate consumes about 253 GiB. If a trial allows another 100 GiB for database overhead outside that measurement, temporary files, WAL and maintenance, with 25% free, the minimum is (253 + 100) / 0.75 = 471 GiB usable. A marketed 500 GB disk is only about 466 GiB before formatting. A dedicated 1 TB SSD is a plausible trial candidate, conditional on measurements. For 30 days at 128 MiB/hour, 2,160 GiB plus an illustrative 400 GiB allowance divided by 0.75 is 3,413 GiB, about 3.67 TB usable. Recalculate for backups, redundancy, actual write endurance and rebuilds. A mirrored pair provides roughly one drive's usable capacity. Keep recovery copies on a separate failure domain.

The D: drive has very little room for a large experiment. Before copying Sequence 2, check **each** destination including Windows temporary space, model cache, Docker virtual disk and database volume. Preflight required bytes plus the reserve. A 20-minute source set at 4 Mbps would exceed D: free space by itself. Aim to mount an existing copy read-only. The preview's 1 TiB policy ceiling applies to managed payload only. Raising it requires validation, migration and physical capacity checks.

## 7. Throughput and backlog

Let R = successfully indexed camera-seconds divided by elapsed worker seconds. One server must sustain R >= 24 for 24 continuous cameras. With a proposed 25% throughput margin target R >= 30. The M11 0.62 reference needs about 39x improvement to break even, or 48x to reach 30. The early sample suggests 299 / 262.7 = 1.14, still about 21x short of break-even. Neither rate is a hardware guarantee.

- At R = 0.62, a day of 576 camera-hours consumes about 929 worker-hours. Each day adds roughly 561 unprocessed camera-hours if processing continuously.
- At R = 24 the server keeps up in ideal conditions but cannot catch up after a stoppage. At R = 30, a two-hour outage produces 48 camera-hours of backlog, requiring 48 / (30 - 24) = 8 hours to recover while new recordings arrive.
- For 32 cameras the same margin requires R = 40. A month is 23,040 camera-hours. At the M11 reference rate this is about 1.41 TiB of derived data and at 4 Mbps about 41.47 TB of source video.

Use completed, non-overlapping, fully searchable intervals as the numerator. Counting tracking, appearance and semantic durations three times exaggerates throughput. Record wall time including ingestion, retries, transfer, database commits and competing search requests. Benchmark offline from a prepared queue and separately measure live delay from recording closure to searchable coverage.

## 8. Proposed one-server design

| Component | Responsibility and limits |
|---|---|
| Recorder or read-only share | Preserve original video under the owner's retention policy. Store stable camera and revision references. Avoid scanning open or changing files. |
| Intake scheduler | Detect closed segments, reconcile missing and overwritten inputs, deduplicate by recording revision, interval, pipeline and model versions. Track per-camera watermarks and gaps. |
| Local inference worker | Keep models loaded, decode once where possible, batch bounded inputs, cap memory, use verified CUDA acceleration if available. Supervise startup, heartbeat and crash recovery. |
| PostgreSQL with pgvector on SSD | Store time/camera references, local tracks, compatible vectors, feature state and audit links. Start with existing exact ranking. Measure before adding another database. |
| Managed media volume | Keep selected previews, evidence and temporary writes separate from the original archive. Include file counts, allocated blocks and cleanup failures in capacity metrics. |
| Review and retrieval | Filter authorized site, time, camera and model before ranking. Fetch full media only for reviewed candidates. Mark indexed, partial, pending, unavailable and expired intervals. |

Use one common work queue. Prioritize live intervals and operator requests, reserve a bounded share for backfill, and prevent one crowded camera from starving the rest. Reuse completed compatible jobs. For missing work present an estimate and explicit approval. Expose queue age and worker health. A search must never silently imply that pending footage contains no matches.

### What to store and what to defer

1. Store per-track time bounds, camera, revision, quality, representative frame timestamps and versioned appearance descriptors. Store enough semantic views to support text retrieval. Keep timestamps so a preview can be regenerated while the original exists.
2. Evaluate one to three good views per track against the current policy. Preserve varied views for occlusion and changing pose. Test a representative pooled vector with labelled queries. Pooling may hide a brief distinguishing detail.
3. Drop redundant intermediate crops only after verifying output dependencies. Current semantic vectors reference media. Deleting rows can invalidate retrieval. Introduce independent thumbnail locators or lazy regeneration and test result rendering before shortening crop retention.
4. Avoid storing decoded frames or every pairwise similarity. For one million tracks, all unordered pairs approach 500 billion entries, roughly 2 TB for four-byte scores alone. Compute top candidates on request. Store only reviewed links and supporting evidence with model versions.
5. Keep text and appearance features separate. A demo requiring jacket search and cross-camera investigation needs both. A deferred appearance stage makes journey review slower and must be labelled. Changing the appearance encoder should rebuild only incompatible dependent outputs when inputs still exist.
6. Benchmark half precision on a copy if vector payload dominates. It approximately halves raw float storage, with smaller savings on whole-system storage. Require a schema and query compatibility plan, ranking comparison and rollback. No automatic conversion of current data.

### Query scaling

M11 measured about 338 ms p95 for exact ranking of 74,800 repeated candidates, excluding the rest of the request. At 1,549 semantic vectors per 1,196 seconds, a full day across 24 cameras could contain about 2.69 million crop vectors and a month about 81 million. This is a density scenario. Full scans can become the next bottleneck even after indexing.

Benchmark exact filtered search first. Inspect query plans and buffers for one camera, all cameras, one hour, one day and full retention. Evaluate date partitions and camera/time indexes, returning only needed columns before fetching large vectors. For broad scopes compare approximate pgvector HNSW and IVFFlat against exact results, including filtered recall, track grouping, index build time, peak memory, disk growth, ongoing insert cost and deletion behavior. Many crops from one track can dominate a short candidate list. Measure distinct-track recall after grouping. Keep exact search for narrow scopes when faster. Avoid duplicating embeddings in another service until measured requirements justify the synchronization and recovery cost.

## 9. Retention and disk pressure

Proposed pilot defaults for evaluation, subject to owner requirements:

| Data | Starting policy |
|---|---|
| Original recordings | Remain under recorder control. Never delete them through cache cleanup. |
| Searchable features | Trial seven rolling days. Preserve the entire demo until showcase acceptance. Reduce the window visibly if capacity is insufficient. |
| Disposable thumbnails | Trial 24 to 72 hours only after lazy regeneration and dependency tests pass. |
| Saved investigation evidence | Explicit protection, access controls, independent expiry and audit trail. Count it against physical usage and report it separately. |
| Temporary files and failed writes | Reconcile abandoned attempts after leases expire. Keep active writes and protected evidence safe. |
| Backups and logs | Limit growth, monitor retention and test restoration. Preserve site configuration, topology, model versions, history and protected evidence. Measure rebuild time before treating derived data as disposable. |

Existing idle eviction and guaranteed rolling coverage are different policies. Recent access to old segments could displace yesterday's untouched footage. Reserve capacity for the guaranteed window, separate optional backfill, and bound protected storage with visible warnings. If the recorder overwrites footage, mark playback unavailable and apply the agreed retention policy to dependent data. A vector cannot reconstruct lost video.

Suggested thresholds per physical volume: warn at 70% used, throttle optional indexing at 80%, stop new unprotected writes at 90% or earlier when forecast writes would exceed a hard free-byte reserve. Set the reserve using worst observed WAL, model migration, scratch and recovery needs. Check before claiming and before committing. If recorder and index share a disk, reserve recording capacity first. Keep read access available during pressure. Never automatically remove source files or protected evidence.

Report managed bytes, actual volume free bytes, daily growth, estimated days left and cleanup failures separately. PostgreSQL row deletion can leave reusable pages inside the database. Verify actual space and reuse after cleanup. Avoid scheduling large table rewrites on a nearly full disk.

## 10. Verification plan and release gates

### A. Finish the eight-camera baseline now

Use the running jacket search. Record attempt counts, segment durations, per-stage elapsed time, retries, worker CPU, GPU utilization, RAM, disk throughput, queue age and coverage. Replay after completion with the same model and scope. Then change the clothing prompt. Verify zero new archive feature jobs on both and record text encoding separately. Confirm returned crops load and point to the right source times.

Run the following read-only SQL on the preview database. Filter by request via the request-work mapping when several searches share a site. The first query measures attempts, including retries. The second measures completed tracking coverage only. Compare against appearance and semantic completion before reporting full readiness.

```sql
SELECT w.stage, w.state, count(*) AS attempts,
       avg(extract(epoch FROM a.finished_at - a.started)) AS mean_seconds,
       percentile_cont(0.95) WITHIN GROUP
         (ORDER BY extract(epoch FROM a.finished_at - a.started)) AS p95_seconds
FROM archive_attempts a JOIN archive_feature_work w ON w.id = a.work_id
WHERE w.site_id = :site AND a.finished_at IS NOT NULL
GROUP BY w.stage, w.state;

SELECT w.stage, count(*) AS jobs, sum(w.output_count) AS outputs,
       sum(extract(epoch FROM s.ends_at - s.starts_at))/3600 AS camera_hours
FROM archive_feature_work w JOIN archive_segments s ON s.id = w.segment_id
WHERE w.site_id = :site AND w.state = 'complete'
GROUP BY w.stage;

SELECT relname, pg_total_relation_size(oid) AS allocated_bytes
FROM pg_class
WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
  AND relname LIKE 'archive_%'
ORDER BY allocated_bytes DESC;
```

Bind :site to a UUID. Relation sizes include all sites, indexes and TOAST. Take before and after deltas in an isolated deployment. Also measure database volume growth, WAL, temporary space, media logical and allocated sizes, backup size and free bytes on the underlying host. Do not sum overlapping metrics. Match each media locator to a readable file and verify a sample through the browser.

### B. Compare optimizations with the same footage

Use at least one crowded and one quiet camera. Run baseline 2 FPS, then 1 FPS, adaptive sampling, fewer representative crops, batched encoding and a GPU worker if available. Change one variable per run. Include startup and warmed timings. Measure short visits, missed tracks, identity switches, text Recall@20, appearance rank-1 and cross-camera retrieval against reviewed labels. Save a fixed evaluation protocol before tuning. Avoid selecting settings on the final showcase based on its answers. Reject speedups that materially degrade the agreed accuracy targets.

### C. Rehearse Sequence 2

Validate all camera folders, actual clocks and overlaps. Mount once, catalogue and calculate free space per volume. Pilot a small representative slice and project remaining hours from measured successful throughput. Ingest the full interval once, recover from interruption, compare unique expected segments to completed stages and record any gaps. Reboot services before the presentation, verify persistent vectors and thumbnails, then run unseen prompts. Keep an independently restorable snapshot of the verified demo. Avoid automatic eviction or model changes during rehearsal.

### D. Decide whether to offer continuous operation

Proposed acceptance criteria, pending measurement:

- Demo: all available intervals indexed, all gaps explained, zero unexpected failed jobs, original files unchanged, replay creates zero new feature jobs. Target p95 under five seconds for the first result page over at least 30 representative warm queries. Measure browser time as well as API latency.
- Pilot: sustain at least 30 camera-hours per hour on a backlogged representative 24-camera workload. Run a 72-hour live soak including concurrent queries and cleanup. Track p95 indexing lag from segment close, agree a maximum with the operator and test outage recovery.
- Storage: retain the agreed window within the reserve under measured peak density, demonstrate rolling expiry, protected evidence survival, safe disk-pressure behavior, database restore and source replacement. Test interrupted writes, duplicate submissions and an offline worker.
- If throughput fails, reduce guaranteed camera count or hours, schedule high-priority zones, validate acceleration or distribute inference. If storage fails, reduce duplicate media, revise retention transparently or increase usable capacity. If indexed search fails, profile retrieval and transfer separately. Never claim complete coverage for skipped footage.

## 11. Decisions to record before R6

1. Is the building providing a recorder share, export directory or supported playback integration? Who owns original retention and how long can a late worker still retrieve a segment?
2. Which cameras and hours must always be searchable? How stale may the index be? What is the recovery time after downtime?
3. What are measured bytes per camera-hour by component at typical and peak activity? Which device holds PostgreSQL, WAL, media, temporary files and backups?
4. Which accuracy loss, if any, is acceptable for fewer samples or compressed vectors? How much preview regeneration delay is acceptable?
5. How long must reviewed evidence remain accessible after original footage expires? Who can protect or release it?
6. Which machine passes the throughput, capacity, accuracy and interactive search gates together? Record actual hardware, model fingerprints and measured results before recommending a purchase.

**Resolution condition:** close this issue only after the demo has a repeatable cold-ingest report, verified warm search and measured storage footprint, and the real installation has a defensible capacity envelope or a clearly documented smaller supported scope. The immediate deliverable is this study. Continuous indexing, new storage policies and hardware procurement remain proposed changes.
