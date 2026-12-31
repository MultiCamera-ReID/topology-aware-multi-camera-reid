# Connecting recordings and starting a search

**Connected** means the server checked the recording and registered its timeline. You can leave Setup during this step. Reopening Setup reads the existing job. Do not submit the same recordings again.

**Searchable** means tracking, photo search and text search have all finished for the same section with compatible models. The percentage covers registered, eligible footage. It may drop while other cameras connect. You can play connected recordings while the first section is being prepared.

Use **Search Camera …** to open a reviewed search of the latest available interval for that camera, up to five minutes. Use Coverage to choose a different time. The search review reports coverage for the selected interval, so it can show 100% even if the site still has hours left to prepare.

## Local comparison on 30 December 2026

The two installations used the same eight full Sequence 1 files, one per camera, starting at midnight in Asia/Kolkata. Each produced 32 five-minute or shorter segments. All eight file fingerprints matched. Both imports completed without failures.

| Measurement | Earlier installation | Revised installation |
|---|---:|---:|
| Folder scan | Not recorded | 1.61 s |
| Import submitted to all eight connected | 642.85 s | 374.60 s |
| Import submitted to first worker pickup | 71.29 s | 60.60 s |
| Queue to first pickup | 0.97 s | 0.37 s |
| First tracking stage | 168.35 s | 225.48 s |
| First photo stage | 251.20 s | 288.48 s |
| First text stage | 230.90 s | 343.58 s |
| Import submitted to first prepared section | 721.99 s | 918.39 s |
| Prepared at shutdown | 30 of 32 | 21 of 32 |

On 1 January 2027 both benchmark stacks were stopped. A read-only report on the preserved databases showed an incomplete run on each side. Neither has a valid full indexing duration. Longest queue-to-pickup times were 3 h 35 min 44 s and 3 h 28 min 29 s respectively. Resume on separate occasions to test recovery. Report downtime separately and use a fresh uninterrupted run for a comparable throughput measurement. U4 used a copy of the revised database, so progress in that copy does not count toward U3.

| Camera | Earlier connection (s) | Revised connection (s) |
|---|---:|---:|
| 0 | 62.61 | 56.50 |
| 1 | 65.86 | 19.15 |
| 2 | 66.34 | 32.09 |
| 3 | 62.53 | 48.22 |
| 4 | 80.12 | 35.55 |
| 5 | 154.55 | 80.20 |
| 6 | 52.52 | 39.27 |
| 7 | 98.32 | 61.87 |

The revised run took about 6 min 17 s from starting the scan to connection, excluding human review. Registration on the Docker mount now reads up to eight 1 MiB blocks concurrently, then feeds them to SHA-256 in order. Small files and systems without positional reads use sequential reads. A short positional read fails validation. Media probing and change detection remain in place.

Connection took 42% less time in this pair of runs. The first searchable section took 196 seconds longer. The revised run shared CPU and memory with the original indexing worker, and other tests were running. Both imports overlapped with processing. The comparison cannot isolate the effect of contention or the filesystem cache. Repeat with a single active installation on an idle host before drawing conclusions about model speed. Do not stop a working operator installation for this experiment.

## Reproduce and close the measurement

1. Use a fresh disposable site and one import, with the source mounted read-only. Keep the model versions fixed. Record scan start, scan response and import submission separately. Do not rescan, reset or change retention during the measurement.
2. In Edge, verify progress after leaving and returning to Setup. Check zero coverage during tracking, pause and resume, and test Search from the first ready interval while other cameras are pending. Verify the reviewed camera and times before submitting. Use the [worker recovery procedure](search_during_indexing.md) on a disposable installation.
3. Run the read-only [connection report](../../scripts/processing/benchmark_connection.sql) with the import ID. In PowerShell, set `$container` to the installation's PostgreSQL container name.

   ```powershell
   $job = docker exec $container psql -U personreid -Atc "select id from archive_import_jobs order by created_at desc limit 1"
   Get-Content scripts/processing/benchmark_connection.sql | docker exec -i $container psql -U personreid -v ON_ERROR_STOP=1 -v job=$job
   ```

4. Record full duration only after all 32 segments finish, all eight cameras show complete coverage and there are no failed jobs. The report uses stored timestamps, so it can be run after completion. The longest queue delay includes dependency waits. The application coverage check additionally enforces current model and tracking dependencies.

Edge tests on the revised site confirmed that the first five minutes of Camera 0 opened a one-camera review and returned results for “A person wearing a white shirt” during partial indexing. Pause and resume used the installed web origin. Simulated responses moved the UI from zero coverage through worker offline, partial coverage and all eight cameras ready without a manual refresh. A physical worker restart during this full run remains untested.
