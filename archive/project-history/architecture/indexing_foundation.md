# R3b media and scheduled indexing

The native worker, evidence API and cache accounting resolve the same logical locator against `ARCHIVE_MEDIA_ROOT`. Existing rows still use `v2_media/<site>/<segment>/<attempt>/<image>.jpg`. The default host directory is `artifacts/v2_media`. Docker mounts the configured host directory at `/app/artifacts/v2_media`. Use the host path in the native worker environment. Keep the rest of the artifacts directory available for existing model and legacy workflows.

## Preview repair

The eight-camera preview already mounted `artifacts/r0-preview/artifacts/v2_media`. The native worker had written to the default `artifacts/v2_media`. The repair copied 3,393 referenced JPEGs for the eight-camera site into the preview directory. Each source JPEG decoded and each copy matched its source checksum. The original trees and recording files were preserved. A read-only kit audit from the preview root verified all 3,393 JPEGs and 10,264,508 logical bytes with zero errors.

After backend recreation, the browser proxy served a restored evidence image as HTTP 200 JPEG. Three additional Camera 0 results matched the observation's source frame and bounding box. The mean absolute pixel differences from the corresponding decoded crops were 2.16, 2.50 and 2.28 on a 0–255 scale. Range reads for the same recording returned HTTP 206.

## Running the preview worker

From the repository root in PowerShell, with the eight-camera preview API running on port 8004:

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8004'
$env:ARCHIVE_HOST_ROOT = (Resolve-Path 'artifacts/r0-preview/worker-archive').Path
$env:ARCHIVE_MEDIA_ROOT = (Resolve-Path 'artifacts/r0-preview/artifacts/v2_media').Path
& .\.venv-worker\Scripts\python.exe -m scripts.processing.archive_worker
```

The default worker serves V2 ingest, archive probes, text queries and legacy semantic batches. To isolate text during indexing, run one worker with `ARCHIVE_ROLE=text` and another with `ARCHIVE_ROLE=ingest`, both with the same API and media settings. The text worker warms the model and handles prompt encoding. The ingest worker handles archive probes and legacy semantic batches as well as V2 video jobs. Separate processes can duplicate model memory. Keep a single API process while prompt handoff is in memory.

`ARCHIVE_APPEARANCE_BATCH=0` preserves per-track inference. Positive values up to 128 allow batching across tracks while pooling each track independently. The option remains experimental pending labelled retrieval checks. The kit's worker changes were ported manually to retain the existing probe logic.

## Local verification

- The focused pytest run passed 20 tests. The kit passed five checks including descriptor grouping and worker role routing with archive probes.
- Two one-minute Camera 0 searches for a blue shirt reused three cached feature jobs each and queued zero. API wall times were 0.531 and 0.625 seconds with 20 results each. The dedicated text worker was running while a separate CPU worker serviced existing video work. These are small warm search samples.
- A matched-input appearance comparison used 50 real crops from 24 tracks. On this CPU, with other processing active, per-track inference took 36.49 and 27.45 seconds. Batches of 16 took 33.25 and 30.30 seconds. The minimum descriptor cosine similarity was effectively 1.0. This test gives no clear speed gain, so per-track inference remains the default.
- A fixed Camera 7 schedule covered 12:55 to 13:00 Asia/Kolkata on 25 December 2026. Its ID is `28a9ac47-71d6-4ded-ab50-c4d9e930d3ba` and its processing request is `bf24dc8a-c82f-45e9-a32b-ddfe92731183`. Pause and resume succeeded through the API. Both persisted states reached completed. The audit verified all 300 camera-seconds and 503 JPEGs totaling 1,625,382 logical bytes with zero media errors.
- The Camera 7 schedule took 264.56 seconds from first claim to last completed attempt, about 1.13 camera-hours per active hour. Tracking took 68.30 seconds for 222 local tracks. Appearance took 83.54 seconds for 210 descriptors. Semantic took 112.58 seconds for 503 descriptors. Request creation to persisted completion was 681.13 seconds including the wait behind earlier work, the pause check and scheduler settlement. These timings cover one segment. The JPEG byte count excludes database and device allocation overhead.
- Two new Camera 7 jacket searches retrieved 20 results each in 0.543 and 0.618 seconds at the API. Both reused all three stages and queued zero jobs. Three returned crops matched their source frames with mean absolute pixel differences of 2.44, 2.55 and 1.33. The video endpoint returned HTTP 206 for each corresponding recording range request.

The R3c search contract still needs to enforce indexed-only retrieval for incomplete scopes. The warm checks here used complete cached coverage.
