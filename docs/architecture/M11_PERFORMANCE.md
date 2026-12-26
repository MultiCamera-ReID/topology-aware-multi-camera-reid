# M11 archive search performance

On 26 December 2026 the local SCOUT preview ran on a host with 16 logical
CPUs, 15.7 GiB RAM and Intel Iris Xe graphics. No CUDA device was available.
With the API and local worker running, use the worker environment with
requests and psutil installed.

```powershell
.venv-worker\Scripts\python.exe scripts/processing/benchmark_search.py 994573ce-32b6-479c-94e8-ec101ae586f2 "Find a person in a red jacket on 2026-12-25 between 12:40 PM and 12:41 PM"
```

Each run saves a new plan and submits a separate search. The default rejects
uncached or in-progress feature work before submission. Use a fixed date.
Only use --allow-indexing for a deliberate first pass on fresh footage.
Pass --worker-pid with the actual Python worker PID to sample resident
memory every 200 ms and CPU use as a percentage of one logical core.

## Results

Five searches reused all 24 jobs each with zero new feature jobs. Text
encoding still runs. Each returned 20 matches with 448 of 480 camera-seconds
covered. API time from planning to the complete result list was 5.446,
2.159, 3.314, 2.268 and 3.386 seconds. Median was 3.314 seconds. Nearest
rank p95 was 5.446 seconds, simply the maximum with five samples. The API
returns all matches together. Browser rendering and JPEG downloads are excluded.

Extending the end to 12:42 PM reused all 24 jobs in 4.651 seconds with
480 of 960 camera-seconds covered. Worker CPU averaged 5.7% and sampled
RSS peaked at 167.1 MiB during this query. Both intervals had gaps.

The 24 completed archive_attempts for eight one-minute segments recorded
284.63 seconds tracking, 185.54 appearance and 300.98 semantic processing
using summed finished_at minus started. That implies about 0.62 camera-hours
per worker-hour if serialized. These historical durations exclude queue
wait and cannot establish sustained capacity.

PostgreSQL pg_total_relation_size summed across archive_tracks,
archive_observations, archive_media and both archive vector tables was
6,955,008 bytes. The site's 748 JPEG files added 2,029,015 bytes.
This works out to about 64.3 MiB per camera-hour on this small sample.
It excludes source video, scheduler tables, WAL and backups. Page allocation
and person density affect this estimate.

## Remaining measurements

Replay fresh clips in an isolated catalogue to measure cold wall time,
decode time and peak memory. Repeat at increasing camera counts and index
sizes. Compare the same clips on CUDA hardware when available. Preserve
the existing preview cache for repeatable warm comparisons.
