# Capacity test kit for projectV2

Use on a test checkout matching [66a6e9f](https://github.com/MultiCamera-ReID/topology-aware-multi-camera-reid/tree/66a6e9f253ea3b4326b7ba9276bc7f2d21ce3ff1) or review the differences first. Extract this folder outside the project. Run PowerShell in the repository root. Set the paths below to your actual locations. No package installation, schema migration or edits to existing recordings are performed by the diagnostic scripts.

## 1. Inventory the files before starting anything

```powershell
$kit = 'C:\Tools\capacity'
$py = '.\.venv-worker\Scripts\python.exe'
$source = 'E:\SCOUT_sequence_2_MP4'
& $py "$kit\capacity.py" --source $source --volume C:\ --volume D:\
docker ps --format '{{.Names}}'
```

Use Python 3.11+ with ffprobe on PATH. The source folder should contain only the intended MP4 files. The tool reports file metadata, not identity, time alignment or proof of complete decoding. Check the actual camera list against the catalogue and verify at least one frame near the beginning, middle and end of each recording. Inspect Docker Desktop's physical disk image location. Free bytes at different paths can refer to the same physical device.

The calculator works without footage. Example for a measured sustained rate of 12 camera-seconds per second and 25 FPS recording:

```powershell
& $py "$kit\capacity.py" --rate 12 --days 7 --fps 25 --mib 128 --mbps 4 --density 1.3 --extra 100
```

The scenario uses CLI inputs, independently of file inventory. Density means selected images per camera-second. Extra means GiB outside derived features, before a 25% free-space allowance. Set --target for a different throughput requirement. The recovery field is null if the service cannot catch up.

## 2. Audit an existing three-stage request

Use a request UUID from the browser network response after submission or from benchmark_search. A site UUID or plan UUID will not work. Get the Postgres and backend names from docker ps. Use a small test request before auditing a whole demo.

```powershell
$db = 'personreid-legacy-on-demand-postgres-1'
$apiContainer = 'personreid-legacy-on-demand-backend-1'
$request = Read-Host 'Existing request UUID'
docker inspect $apiContainer --format '{{json .Mounts}}'
docker inspect $db --format '{{json .Mounts}}'
& $py "$kit\audit.py" $db $request --artifacts .\artifacts
```

The script uses psql inside the selected Compose database container with its configured POSTGRES_USER and POSTGRES_DB. It executes a read-only snapshot and rolls back. It needs Pillow for --artifacts. It reads all request locators into memory, so keep this check to demo-sized scopes. No API endpoint is called. Correct --artifacts if the backend is bound to another host directory. A path error is a reason to investigate the mount, never evidence of an orphan.

- Read complete_current_camera_s against requested_camera_s and check every gap. Each interval must have all three matching work fingerprints, complete states and a current available revision. Time is clipped and unioned per camera. This measures database flags. It cannot certify vector correctness, byte-for-byte source identity or the presence of people.
- Inspect invalid_or_incomplete, overlapping_complete_intervals_s, host.errors and the first failures. Check one returned locator inside the backend using the command below. Compare several actual result images in the browser to playback times. A successfully decoded JPEG can still show the wrong observation.
- Compare persisted_state and active_links to the work summary. Recheck once the worker has finished. If a completed foreground request remains queued with active links, inspect request finalization before enabling automated expiry. The site deletion queue is site-wide.
- The tool does not calculate throughput from a reused request. For a fully cold, isolated run, measure wall time from submission through the last durable successful stage and divide unique completed camera-seconds by that duration. Use aligned segments or report boundary work separately.

```powershell
$loc = Read-Host 'Relative locator beginning with v2_media/'
docker exec $apiContainer python -c "import pathlib,sys; p=pathlib.Path('/app/artifacts') / sys.argv[1]; print(p, p.is_file(), p.stat().st_size if p.is_file() else None)" $loc
```

## 3. Optional worker experiment

This is the only supplied source patch. It adds two opt-in switches and leaves baseline defaults in place. Test away from active jobs. Keep your existing checkout and its uncommitted changes intact. On an isolated copy with the same models, dependencies and artifacts available, run:

```powershell
git status --short
git apply --check "$kit\worker.patch"
if ($LASTEXITCODE -ne 0) { throw 'Worker differs. Review the patch manually.' }
git apply "$kit\worker.patch"
if ($LASTEXITCODE -ne 0) { throw 'Patch was not applied.' }
& $py "$kit\test_kit.py"
```

For a same-crop test, choose a completed attempt directory containing several track JPEGs directly, for example artifacts\v2_media\SITE\SEGMENT\WORK-a1. Use the same registered model for all comparisons. This command never publishes vectors.

```powershell
$cropFolder = Read-Host 'Completed attempt folder containing JPGs'
$env:ARCHIVE_DEVICE = 'cpu'
& $py "$kit\compare_batches.py" $cropFolder --size 16 --repeats 3
```

A ratio above 1 means less median elapsed time for appearance encoding. Compare 8, 16 and 32, watch peak memory and inspect minimum paired cosine. A high cosine does not guarantee the same retrieval results. Test on both quiet and crowded clips. This script uses filenames for grouping and limits the sample to 200 tracks by default. Full pipeline tests must use normal database mappings.

For the real worker's offline benchmark, provide MP4s of at least 120 seconds. The reference script writes temporary derived JPEGs in artifacts and cleans its own temporary directory on exit. There are no API calls or database writes in this benchmark.

```powershell
$quiet = Read-Host 'Quiet MP4'
$busy = Read-Host 'Busy MP4'
foreach ($n in 0,16,16,0) {
    $env:ARCHIVE_APPEARANCE_BATCH = "$n"
    & $py -m scripts.processing.benchmark_worker $quiet $busy $quiet $busy --seconds 120
    if ($LASTEXITCODE -ne 0) { throw 'Benchmark failed' }
}
```

Treat the first invocation per process as cold. Compare later occurrences of the same clip. Change only ARCHIVE_DEVICE to cuda on a verified CUDA machine. Batch 0 is the original per-track loop. Positive values up to 128 pool across tracks for model inference and restore the same per-track grouping before descriptor calculation. A different batch shape may change floating-point outputs. Use a separate test database for publication until model and ranking parity are verified.

## 4. Isolate text prompts

Only run the next commands against your intended test API. An ingest worker claims and publishes real pending work. Keep a single API process because this revision keeps the text handoff in memory. Stop the old combined worker after its job finishes. Set the same actual test API URL in the two PowerShell windows. Check RAM first. The current semantic encoder loads the whole model in each process.

Window A serves only new text queries and warms up the text model. For an already fully indexed rehearsal, this is the only V2 worker needed for clothing text prompts.

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8011'
$env:ARCHIVE_ROLE = 'text'
$env:ARCHIVE_DEVICE = 'cpu'
.\.venv-worker\Scripts\python.exe -m scripts.processing.archive_worker
```

Window B ingests queued work and retains legacy V1 semantic batch handling. Leave this off for the fully prepared presentation unless new work is intentional.

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8011'
$env:ARCHIVE_ROLE = 'ingest'
$env:ARCHIVE_DEVICE = 'cpu'
$env:ARCHIVE_APPEARANCE_BATCH = '0'
.\.venv-worker\Scripts\python.exe -m scripts.processing.archive_worker
```

For a cached prompt test use the existing benchmark in a third window. It creates request history and updates access times. With default flags it rejects fresh or shared work. Repeat with different supported descriptions and time ranges within the prepared window.

```powershell
$site = Read-Host 'Test site UUID'
$prompt = Read-Host 'Prompt including actual fixed date and time range'
.\.venv-worker\Scripts\python.exe -m scripts.processing.benchmark_search $site $prompt --api http://127.0.0.1:8011 --runs 3
```

The stock benchmark times out after 1,800 seconds of waiting. Use fixed-range schedules and a separate monitor for a multi-hour full ingest. The patch does not change the app's wait for unfinished features within a partially indexed request.

## 5. Roll back

Stop the test workers between jobs. In each worker shell set ARCHIVE_ROLE to all and ARCHIVE_APPEARANCE_BATCH to 0 or start a fresh shell without these settings. Keep the intended API URL. Only on the otherwise unmodified test checkout, reverse the exact patch if desired.

```powershell
git apply --reverse --check "$kit\worker.patch"
if ($LASTEXITCODE -eq 0) { git apply --reverse "$kit\worker.patch" }
```

## Verification boundary

The patch applied and reverse-checked against the pinned source. Five tests covered arithmetic, interval merging and stage rejection, valid and missing JPEGs, deterministic synthetic embedding grouping including batch boundaries, and role routing with mocked calls. A generated H.264 clip exercised ffprobe. The real Docker/psql path, model inference, hardware acceleration, UI latency and archive quality require your installation. The patch does not implement retention, database or planner changes.
