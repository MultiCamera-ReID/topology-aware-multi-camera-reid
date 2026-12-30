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

## Fresh CPU inference

Run from the repository root in the worker environment. Temporary crops
are removed on exit. This uses the worker's actual models with an in-memory
adapter for inputs and outputs. It excludes database writes, HTTP, queue
delay, Python startup and the initial video duration probe.

```powershell
.venv-worker\Scripts\python.exe -m scripts.processing.benchmark_worker archive/scout_frames_preview/cam_0/sequence1_cam_0.mp4 archive/scout_frames_preview/cam_1/sequence1_cam_1.mp4 --seconds 10
```

| First 10 seconds | Tracking including crops | Appearance | Semantic | Total | Process peak MiB |
|---|---:|---:|---:|---:|---:|
| Camera 0, original worker, fresh process | 12.79 | 9.21 | 13.86 | 35.87 | 1775 |
| Camera 0, shared frame decoding, fresh process | 10.02 | 11.49 | 17.08 | 38.59 | 1740 |
| Camera 1, shared frame decoding, models loaded | 2.62 | 3.87 | 5.00 | 11.50 | 1740 |

The Windows working set peak is cumulative across clips. CPU usage averaged
316.5% and 387.9% of one logical core for the last two rows. Camera 0
produced 29 tracks, 81 observations, 27 appearance vectors and 53 semantic
vectors in both runs. Equal counts alone cannot establish numerical parity.
Camera 1 had only 19 semantic vectors, so the difference includes scene
density. Tracking took less time on camera 0, but overall time increased.
Repeat runs are needed before attributing a speed change to shared decoding.

## End-to-end cold search

The isolated M11 stack uses a fresh PostgreSQL volume, a separate API and a
dedicated Windows worker. The seed script copies only catalogue, site and
topology tables from the local demo. It refuses an already populated target.
The archive mount is read-only. The worker writes new JPEGs under unique
work IDs in the shared artifacts tree. Keep the preview worker on port 8003.

From the repository root, start the benchmark stack and wait for its API.

```powershell
$env:POSTGRES_DB='m11_cold'
$env:POSTGRES_PORT='55451'
$env:API_PORT='8011'
docker compose -p scout-m11 up -d --build --wait backend
.venv-worker\Scripts\python.exe -m scripts.processing.seed_benchmark
$env:API_BASE_URL='http://127.0.0.1:8011'
.venv-worker\Scripts\python.exe -m scripts.processing.archive_worker
```

Run this in a second terminal against a fresh camera. For the two-camera
run replace the camera argument with the two UUIDs for cameras 5 and 2,
each preceded by its own `--camera`. Omit `--cold` for a cached replay.
Use `--worker-pid` with the Python child process for resource sampling.

```powershell
$site='994573ce-32b6-479c-94e8-ec101ae586f2'
$query='Find a person in a red jacket on 2026-12-25 between 12:40 PM and 12:42 PM'
.venv-worker\Scripts\python.exe -m scripts.processing.benchmark_search $site $query --api http://127.0.0.1:8011 --runs 3 --cold --camera 223ca2d9-2490-450d-a186-ebd0f33d5c9e
```

The CLI prints request IDs. Inspect one with the following command after
setting `$requestId` to its UUID.

```powershell
Get-Content -Raw scripts/processing/benchmark_stages.sql | docker exec -i personreid-legacy-performance-postgres-1 psql -U reid_user -d m11_cold -v request=$requestId
```

Each camera had 60 seconds of footage during the two-minute window. The
API correctly returned partial results. Wall time includes prompt planning,
camera review, submission, database writes, polling and text retrieval.
Polling at 500 ms adds some timing uncertainty. Cold refers to feature jobs.
The operating system may already have input files in memory.

Camera 1 took 74.575 seconds with a fresh worker. SQL showed 19.131 seconds
of tracking, 23.921 seconds of appearance encoding and 29.174 seconds of
semantic encoding. The worker stored 35 tracklets, 35 appearance vectors
and 87 semantic vectors. Two repeats reused all three jobs and took 1.348
and 1.137 seconds. All three returned 20 matches. The worker peaked at
1,727.8 MiB sampled RSS and averaged 307.5% CPU across the three requests.

Cameras 5 and 2 together took 84.757 seconds for 120 camera-seconds
with six fresh jobs and models already loaded. Tracking took 27.845 seconds,
appearance 23.269 and semantic 29.982. Repeats took 2.681 and 2.783 seconds.
Sampled peak RSS was 1,320.1 MiB and average CPU was 328%. Different scene
densities and model startup costs prevent a direct scaling comparison.

Combining cameras 1, 2 and 5 and changing red jacket to blue shirt reused
all nine jobs. Three searches returned 20 results each in 2.155, 2.537 and
2.741 seconds. SQL confirmed reuse across 93 tracklets, 92 appearance vectors
and 191 semantic vectors. These timings measure retrieval, not match accuracy.

The isolated stack was stopped with its database volume retained. Skip the
seed step when restarting that volume. Use cached replay for these three
cameras or select previously unprocessed cameras for a fresh run.

## Exact vector ranking at increasing candidate counts

Run against the SCOUT demo with one semantic model. The script rolls back
its temporary tables after collecting the measurements.

```powershell
Get-Content -Raw scripts/processing/benchmark_vectors.sql | docker exec -i personreid-legacy-on-demand-postgres-1 psql -U reid_user -d m1_m5_preview -v site=994573ce-32b6-479c-94e8-ec101ae586f2
```

Each replica preserves the grouping of the 748 SCOUT crop vectors into
tracks. PostgreSQL computes exact cosine distances to one fixed vector,
selects the closest crop per track within each replica and takes the best
20 tracks. Each size gets one warm-up and 20 measured runs. The table
reports discrete percentiles and the temporary candidate relation size.

| Candidates | Relation bytes | Median ms | p95 ms |
|---:|---:|---:|---:|
| 748 | 2,203,648 | 3.00 | 4.11 |
| 7,480 | 21,348,352 | 26.74 | 43.39 |
| 74,800 | 212,852,736 | 297.23 | 338.44 |

Ranking cost grew approximately in proportion to candidate count. The
largest set contains repeated embeddings. These measurements exclude
catalogue joins, text encoding, appearance vector transfer, topology and
HTTP. They cannot predict full search latency on a month of real footage.
A separate CPU worker was active during this run.

Repeating after the benchmark worker exited gave median/p95 times of
2.87/8.77 ms, 24.23/31.21 ms and 291.24/337.02 ms respectively.

## Video decoding profile

Append `--tracking-only` to the fresh CPU command above to skip both encoders.
The instrumented worker times synchronous OpenCV read, grab and retrieve
calls. Opening and seeking are recorded separately. These are caller wait
times and may include I/O and pixel conversion. The first pass reads
100 frames, and the second advances through 91 frames to extract crops.

| Clip | First pass s | Crop pass s | Open and seek s | Other tracking work s | Total s |
|---|---:|---:|---:|---:|---:|
| Camera 0 | 0.480 | 0.198 | 0.060 | 7.541 | 8.279 |
| Camera 1 | 0.488 | 0.143 | 0.131 | 1.169 | 1.930 |

Other work includes detector initialization on camera 0, inference,
tracking, selection and JPEG writes. Peak Windows working set was 563 MiB.
Both clips reproduced the earlier track and observation counts. During a
separate full worker run that overlapped the SQL benchmark, total processing
took 189.14 and 41.21 seconds. The large variation warrants repeated
measurements under controlled host load before sizing a deployment.

## Longer independent footage

The CPU worker processed sequence 2 camera 5 frames 10500 through 11699,
encoded in order as 1920 × 1080 MPEG-4 video at 10 fps. This is a separate
two-minute clip from the sequence 1 catalogue. The following command uses
the locally generated clip and leaves the source images intact.

```powershell
$env:ARCHIVE_DEVICE='cpu'
$env:OMP_NUM_THREADS='4'
$env:MKL_NUM_THREADS='4'
.venv-worker\Scripts\python.exe -m scripts.processing.benchmark_worker artifacts/m11-sequence2-5-120s.mp4 --seconds 120
```

Tracking took 25.85 s including 7.36 s in video reads. Appearance took
35.58 s and semantic encoding took 37.07 s. Total worker time was 98.49 s,
with 1,732 MiB peak working set and 307.5% average CPU. The worker produced
68 tracks, 172 observations, 68 appearance vectors and 131 semantic vectors.
The offline benchmark excludes API and database time. This single scene
does not establish sustained capacity for 32 cameras.

## Processing estimates

The review screen reports new, shared and cached job counts. The estimate
uses full durations of segments requiring new work, even for a partial
overlap. For each stage, divide summed worker time by summed footage time
for up to 50 recent successful attempts at this site with the same feature
fingerprint. Multiply by new footage seconds for that stage and sum across
stages. Missing history uses the camera 1 CPU reference above. The response
identifies those stages in `estimate.baseline_stages`.

The estimate assumes one worker. It excludes queue delay, pending shared
work, retrieval and playback. Changes in hardware, scene density and host
load can affect it. Save edits to refresh the estimate before submission.
The preview returned zero new seconds for 24 cached jobs and 72.23 seconds
for an uncached one-minute plan with no matching history.

## Hardware and profiles

The minimum **demonstrated** host for the full local stack is the available
Core i5-13500H laptop with 16 logical processors, 16 GB RAM, Docker Desktop,
Python 3.11 and CPU inference. A dedicated GPU is optional. No lower RAM
limit was measured. For a student deployment start with 16 GB RAM, one
worker and an SSD with space for the models, database and crop cache in
addition to the original archive. Prefer 32 GB for a shared development
machine or concurrent services. This is planning guidance, not a measured
requirement. Use observed storage growth and available disk space before
expanding the indexed scope.

Set `ARCHIVE_DEVICE` in the worker environment or root .env, then restart
the worker. The default `auto` uses CUDA when available and otherwise CPU.
`cpu` forces all three archive models onto CPU. `cuda` requires a working
CUDA PyTorch installation and fails at startup if unavailable. Benchmark
the same footage on a CUDA host before estimating GPU capacity. No CUDA
hardware was available for M11.

## Switching the appearance encoder

Keep `ARCHIVE_REID_MODEL=base` until a compatible 1280-dimensional Stage 2
encoder is registered. Follow the [training guide](../../../docs/guides/clipreid_finetuning.md).
Use the project importer with the checkpoint and its verified SHA-256.

```powershell
.venv-worker\Scripts\python.exe -m scripts.processing.import_encoder $checkpoint --sha256 $digest --manifest $manifest
```

Set `ARCHIVE_REID_MODEL` in .env to the returned encoder ID and recreate
the backend with the same Compose project, database and ports. The API
and workers need access to the same artifacts/encoders directory. Keep
previous registrations to support outstanding work. New plans pin the
encoder ID and tracking fingerprint in the appearance work key. Existing
frozen keys remain compatible. Retrieval uses the plan's model identity.
Changing this setting leaves tracking and semantic keys intact, allowing
reuse when their inputs remain available. Return to `base` to roll back.
The semantic text model is independent. A real tuned checkpoint still
needs reload and accuracy evaluation before M17.
