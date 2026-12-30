# M0 | Project V2 baseline audit

26 December 2026 · branch `projectV2` · source revision `19dab87`

[V2 blueprint](../../../docs/architecture/archive_platform_blueprint.md) · [M1 implementation plan](initial_archive_platform_plan.md)

## Decision

Proceed with an additive archive schema. Keep the V1 experiment and recording-session paths operational. Three findings drive this decision.

1. The database limits camera numbers to 0–7. Run-level identity, one source per camera and model constraints prevent a session from representing a month-long archive.
2. Pair decisions occupy 87.1% of the measured user-table footprint. The resolver also allocates dense matrices. Carrying that design across an entire archive would make memory and storage grow quadratically.
3. On the saved automatic replay, combined scoring gained 0.20 percentage points of pair F1 over appearance while losing 6.66 points of precision. Timing alone scored slightly higher F1 than combined. Evidence for a spatial improvement remains open.

## Evidence and boundaries

M0 used SELECTs and EXPLAIN ANALYZE on SELECT inside read-only transactions against the existing scout7 database. Browser checks used fresh headless Chrome pages. The CPU run wrote to a disposable directory. No service rebuild, migration, upload, model installation, data import or live write-path test was performed. Existing Docker images and source HEAD are separate evidence sources.

### Dataset inventory

Use the supplied local SCOUT tree through `SCOUT_ROOT`. Keep paths, images, crops and credentials outside Git. The local inventory contains 105,280 extracted JPEGs and 50 ZIP files. Sequence 1 has 11,960 JPEGs each for cameras 0–7. Sequence 2 has 1,200 each for cameras 0, 2, 5, 6, 7, 8, 9 and 10. The directory also contains annotations, timestamps, calibrations and meshes. Archive contents and full corpus completeness were not verified. Only two MP4s were present under `data/raw`. Extracted frames cannot establish recorder seek, codec or variable-frame-rate behaviour.

The [processing guide](../../../docs/guides/automatic_camera_processing.md) and CLI restrict SCOUT validation to sequence 1, cameras 0–7 and frames [7800,9600). An exploratory detector-only timing probe directly read the first 36 lexicographically sorted camera-0 JPEGs before this restriction was checked. It crossed the validation boundary. No labels were read for the probe, no predictions were saved and its results are excluded. Use the guarded CLI for all further measurements. Record this exposure before making any sealed-split claims.

### Fresh measurements

| Check | Observed result |
|---|---|
| Windows host | i5-13500H, 12 cores, 16 logical processors, 15.7 GiB visible RAM, about 2.4 GiB free at sampling, Intel Iris Xe. D: had 10,436,087,808 bytes free. |
| Worker | Torch 2.2.2+cpu, CUDA unavailable, OpenCV 4.11.0. Local YOLOv8n, YOLOv8s and ViT-B/16 weights present. |
| Validation smoke | Sequence 1, cameras 1 and 2, [8400,8420), default pipeline, four Torch threads. 40 frames, 309 detections, 16 tracks, 44 crops, 16 descriptors, zero excluded. |
| Pipeline performance | Internal timer 16.747 s, 2.388 frames/s, peak process working set 1,338,769,408 bytes. Camera stages 4.050 and 1.764 s. Verification passed with no missing, repeated or reversed timestamps. |
| Unit suite | 97 passed, 3 skipped, 1 warning in 14.95 s. Main environment lacked Ultralytics and TrackEval. Encoder checkpoint rehearsal requires explicit opt-in. TestClient emitted an httpx deprecation warning. |
| Web source | TypeScript no-emit check exited 0. |
| Service health | Five healthy containers. HTTP 200 for regular root, rehearsal release, API readiness, replay evaluation and topology. |
| Rendered Chrome | Port 5173 root showed Cameras and eight cameras. Port 15180 rendered release review, upload sessions with eight-camera limit and person search with recording selector. |

The CPU result covers detection through descriptor generation. It excludes semantic inference, association, ingestion, search and browser latency. Single short samples include startup effects. Neither sustained throughput nor minimum hardware follows from them. The existing local `artifacts/runs/phase51_full` manifest and performance record report 14,400 frames, 1,308 descriptors, 6,665.51 s and 2.16 FPS on CPU with YOLOv8s at 1280, revision `db4c78f`. That historical record uses a different root and configuration. Recheck free space before creating a working database copy.

## Database inventory and query cost

PostgreSQL 16.15, pgvector 0.8.6, Alembic `0005_maps`. Five completed runs. Exact counts follow from per-run aggregates. A semantic count here means a populated embedding.

| Run prefix | Mode | Channels | Tracks | Appearance | Semantic | Observations | Decisions |
|---|---|---:|---:|---:|---:|---:|---:|
| 55aedbc4 | saved | 8 | 1939 | 1308 | 3660 | 161273 | 736552 |
| 044d3db5 | scout | 2 | 17 | 16 | 46 | 278 | 63 |
| cb13b3c0 | scout | 2 | 17 | 16 | 0 | 278 | 63 |
| 2fe31392 | scout | 2 | 17 | 16 | 0 | 278 | 63 |
| cc9f438c | video | 1 | 0 | 0 | 0 | 0 | 0 |

The saved replay has 631 tracks marked `no_eligible_crop`. Camera 5 has 294 descriptors for 300 tracks, camera 6 has 140 for 269. Check crop eligibility by camera before attributing low recall to topology. No existing semantic row had a null embedding, yet two populated runs have no semantic rows. Completion must be tracked independently per feature and interval. The zero-track video is a useful migration fixture for distinguishing empty from unknown.

| Relation | Allocated bytes including indexes and TOAST |
|---|---:|
| decisions | 753,057,792 |
| observations | 86,302,720 |
| semantic_crops | 12,173,312 |
| vectors | 9,076,736 |
| identities | 2,490,368 |
| All 23 user tables | 865,001,472 |

These allocations include database overhead and exclude external media, WAL and backups. They mix experiments. Do not extrapolate bytes per camera-hour without matching source duration, unique recordings, stage configuration and media inventory.

No HNSW or IVFFlat index was present. A single exact cosine top-20 SQL probe read 1,308 replay vectors, filtered 48 others, used a sequential scan and top-N heapsort and took 52.005 ms of executor time. This diagnostic uses an existing vector as query. It excludes query encoding, API work and network time. Benchmark exact versus approximate search under identical filters at larger cardinalities before adding an index.

## What the saved replay establishes

Replay `55aedbc4-d552-451d-a7e6-c3ab90e323e3`. Values below are stored evaluation outputs re-read during M0. Full inference and ground-truth evaluation were not repeated.

| Identity variant | Precision % | Recall % | F1 % |
|---|---:|---:|---:|
| Appearance | 79.40 | 1.02 | 2.02 |
| Generic | 79.47 | 1.03 | 2.04 |
| Adjacency | 79.97 | 0.98 | 1.93 |
| Timing | 72.58 | 1.14 | 2.25 |
| Combined | 72.74 | 1.13 | 2.22 |

Stored tracking metrics in percent are AP50 42.79, HOTA 32.19, IDF1 43.73, MOTA 31.26, precision 76.85 and recall 43.91. Tracking IDF1 and cross-camera pair F1 measure different tasks. The [Step 12 split](../../../docs/guides/match_review.md) uses annotated development views with 21 held-out identities and 111 views. Keep its denominators separate. Repeat the five variants on identical candidate sets with fixed encoder, clocks and graph revision. Report missing descriptors, false merges, missed links and uncertainty across identities. Measure prompt scope savings separately against exhaustive coverage.

## Reusable components and gaps

| Area | Existing implementation and evidence | V2 work |
|---|---|---|
| Input and API | [Contracts](../../../app/api/contracts.py) cap sources at eight and validate SCOUT frame ranges. [Storage](../../../app/storage/legacy_run_schema.py) keys run videos by run and camera. [Sessions](../../../docs/guides/recording_sessions.md) provide offsets, revisions, previews and resumable uploads. | Introduce permanent cameras, source revisions, availability and UTC intervals. Preserve SCOUT restrictions in the experimental path. No evidence of a general recorder connector or archive-wide permissions in this workflow. |
| Scheduling | [Queue worker](../../../scripts/processing/queue_worker.py) polls, claims a candidate and starts semantic and image threads. [Job runner](../../../scripts/processing/job.py) handles tracking, association, evaluation and parent re-encoding. | Reuse stages and lease concepts. Add segment keys, shared subscribers, stale-attempt protection and per-feature checkpoints. Docker health cannot establish that native threads are running. |
| AI | [Pipeline](../../../scripts/processing/run_pipeline.py) iterates cameras, starts independent trackers and batches crops. [Defaults](../../../configs/pipeline.yaml) use YOLOv8n at 640, batch 4, up to three crops and selection batch 16. [Frozen encoder](../../../app/reid/encoder.py) checks upstream revision and weights, then selects CPU or CUDA. | Pin effective config, source and model hashes. Measure fragmented tracks across boundaries, cold startup, model reuse and memory under concurrency. Preserve the existing 1,280-dimensional descriptor contract. |
| Topology | [Scorer](../../../app/topology/scoring.py) returns base evidence for missing times or unknown edges and can reject blocked paths, impossible overlaps and travel bounds. [Map API](../../../app/api/maps.py) supports revision history and reassociation. | Separate site revisions from run copies. Track clock uncertainty and partial coverage. Test missing edges, overlaps and drift. Preserve reason codes for review. |
| Association | [Resolver](../../../app/association/resolve.py) rejects mixed run/encoder inputs, allocates an N×N matrix per variant and enumerates pairs. | Five float64 matrices at 10,000 tracks alone require 4 GB. Bound candidate sets in production and measure lost recall. Keep complete decision exports in research mode. |
| Retrieval | [Image scores](../../../app/api/images.py) materialise a run/model score dictionary. [Semantic search](../../../app/api/semantic.py) ranks crops per track within a run. [Semantic migration](../../../alembic/versions/0004_semantic.py) uses 512 dimensions. | Add permission, camera, time and model filtering, bounded pages and stage coverage. Reuse embeddings across compatible requests. |
| UI | [React entry](../../../web/src.tsx) routes release, sessions and preview surfaces. [Release record](../reports/product_review_release_record.md) documents separate rehearsal and regular builds, exports and manual sign-off. | Rendered pages confirm entry points only. Add scope preview, coverage, cache estimates, shared job controls and traceable review. Keep release sign-off independent of M0. |

## Reproduction and pending measurements

From the repository root, set the local SCOUT root outside version control. Use fresh temporary output per run. The verification command expects the worker output directory.

```powershell
.venv-main/Scripts/python.exe -B -m pytest tests/unit -q -rs -p no:cacheprovider
web/node_modules/.bin/tsc.cmd --noEmit -p web
$auditOutput = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
.venv-worker/Scripts/python.exe -B -m scripts.processing.run_pipeline --root $env:SCOUT_ROOT --cameras 1 2 --start-frame 8400 --end-frame 8420 --run-id m0cpu --output $auditOutput
.venv-worker/Scripts/python.exe -B -m scripts.processing.verify_run (Join-Path $auditOutput m0cpu)
```

Run against a read-only snapshot for comparisons. Use exact counts because estimated live tuple counts were zero on populated tables.

```sql
BEGIN READ ONLY;
SELECT relname, pg_total_relation_size(relid) FROM pg_stat_user_tables ORDER BY 2 DESC;
SELECT run_id, count(*), count(exclusion) FROM tracklets GROUP BY run_id;
SELECT kind, payload FROM evaluations WHERE run_id LIKE '55ae%' AND kind IN ('tracking','identity');
EXPLAIN (ANALYZE, TIMING OFF)
SELECT track FROM vectors WHERE run_id LIKE '55ae%'
ORDER BY embedding <=> (SELECT embedding FROM vectors LIMIT 1) LIMIT 20;
ROLLBACK;
```

Remaining evidence requires isolated integration writes, full evaluation or V2 instrumentation. Measure cold and repeated text/image search p50/p95, partial cache reuse, decoding and storage per camera-hour, concurrent ingestion, cancellation/recovery and retention on a restored copy. Verify actual source playback, GPU execution and commercial recorder compatibility separately. No capacity guarantee for 32 cameras follows from this audit.
