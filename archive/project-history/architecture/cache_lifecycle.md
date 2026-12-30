# M13 cache limits and retention

M13 adds a per-site budget for derived archive data. Original recordings stay
at their registered archive source. The API mounts that source read-only and
cleanup only handles derived crops in `artifacts/v2_media/<site-id>` plus
appearance and semantic vectors owned by that site.

## Policy and capacity

Every site starts with a 10 GiB cache budget, a 30-day idle expiry and a
30-day evidence crop retention period. New sites receive the same defaults.
`PUT /v2/sites/{site}/cache` updates
`max_bytes`, `max_age_days` and `crop_retention_days`. Sizes are bounded to
64 MiB–1 TiB; each age is bounded to 1–365 days.

`GET /v2/sites/{site}/cache` reports vector payload bytes, managed crop
bytes and file count, total managed bytes, budget utilization and remaining
budget. This is a cache estimate: it excludes PostgreSQL indexes, metadata,
WAL, database backups and temporary worker files. Capacity growth is sampled
at most hourly. After samples span at least one day, the API estimates days to
the limit from the observed positive daily growth over up to seven days. It
returns no forecast when history is too short or usage is not growing.
Existing feature work receives a fresh idle timestamp during the migration, so
the first cleanup cannot immediately expire pre-existing results.

The API endpoints are visible in Swagger at `/docs`. For a site ID, use
`GET /v2/sites/{site}/cache` to inspect usage. `PUT /v2/sites/{site}/cache`
accepts `{"max_bytes":10737418240,"max_age_days":30,"crop_retention_days":30}`.
Request `GET /v2/sites/{site}/cache/cleanup-preview` before manual cleanup.
Submit its `review_key` in the JSON body of `POST /v2/sites/{site}/cache/cleanup`
within five minutes. If the scope or saved policy changes, request another preview.

## Expiry and eviction

The API runs maintenance every five minutes and exposes
`POST /v2/sites/{site}/cache/cleanup` for a reviewed pass. It considers the
least recently accessed complete tracking segments whose related feature jobs
are all older than the configured idle expiry. Segments with active queued,
running or paused request subscribers, or a running lease, are protected.
When the budget is over, it evicts semantic and appearance vectors from the
oldest eligible segments first. Their crops stay available until the separate
evidence-retention deadline. After that deadline, crops and all dependent
feature data are removed, even if the site is under budget. This can leave the
site above budget when the remaining crops are still within retention.

Vector eviction marks the semantic and appearance jobs `evicted`; later
searches can recompute those vectors from retained crops. Full expiry removes
derived vectors, crop records, observations and track rows, then marks all
segment feature jobs `evicted`. A later search can rebuild the segment from
the still-registered recording. Old search evidence expires with its crop
retention period. Abandoned, unreferenced attempt files also expire after the
crop-retention deadline, and are left alone while any site worker lease is
running. Crop deletion uses a durable database queue; failed file
removals remain queued for another maintenance pass. Every locator is checked
against the managed site cache root before deletion. Cleanup never accesses
the archive source mount.

The endpoint reports evicted segments, queued and removed files, failures,
bytes released and whether the target was reached. It does not delete recent
or active work to force a budget. If all remaining data is protected or newer
than its idle expiry, usage can remain above the configured budget until a
later pass makes work eligible.

## Verification

- Migration `0014_archive_cache_policy` upgrades from M12 and seeds policies
  for existing sites without changing their recordings or cached features.
- The M5 preview database upgraded through `0014_archive_cache_policy` with
  its existing data volume preserved.
- The SCOUT demo site reported 3,241,188 vector bytes and 2,519,291 registered
  crop bytes. A cleanup pass with the default 10 GiB budget evicted zero
  segments, removed zero files and preserved all 24 completed jobs.
- An isolated synthetic segment with a 70 MiB crop exceeded a 64 MiB budget.
  Cleanup removed its recomputable vectors but kept the crop, media row and
  tracking result, and correctly reported the still-protected budget overage.
  After lowering that disposable site's crop-retention interval to one day,
  the next pass removed the crop, media and track rows and marked the segment
  stages evicted. The crop file was deleted from the managed cache.
- Python compile and Ruff checks pass for the cache API, search access tracking,
  migration and application startup.

This confirms the current local preview path. The estimate is not a disk quota;
deployment sizing must include PostgreSQL index/WAL growth and model/runtime
storage separately. Long-term forecast behavior needs at least 24 hours of
samples from the target installation.
