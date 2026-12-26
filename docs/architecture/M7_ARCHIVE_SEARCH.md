# M7 archive search and evidence

M7 connects the reviewed M6 prompt plan to M5's persistent work queue. A user
submits an idempotent request; the trusted local worker opens only the
registered files and requested intervals, detects and tracks people at 2
samples per second, saves quality-selected person crops, creates CLIP vectors,
and stores tracks, observations, media locators and vectors in the V2 archive
tables. Search returns the best matching crop per local track, with camera,
time, detector confidence and cosine similarity. The stored footage remains in
its configured archive location.

## User flow

1. Open `/investigate`, choose a registered site and submit a supported person
   prompt with a time range and optional registered location.
2. Review the camera and time scope, including topology-expanded cameras and
   catalogue coverage. Correct the scope if needed.
3. Select **Start archive search**. The request is attached to deduplicated M5
   tracking and semantic work. Progress is polled from the request API.
4. Once work completes, inspect matching person crops, cameras, timestamps,
   confidence and cosine similarity. A partial result status means some
   requested footage was missing or could not be processed.

The site chooser marks sites with current available archive recordings and
opens the first such site by default. This avoids sending a first-time demo
search to an empty registry when a populated site is already configured.

No recording upload or full-archive index is required. The current worker uses
OpenCV for standard video files and runs as a trusted local process beside the
archive. Vendor-specific camera playback integrations are outside this stage.

## API

- `POST /v2/sites/{site}/search-plans/{plan}/submit` with an
  `Idempotency-Key` creates/attaches a search request.
- `GET /v2/sites/{site}/work-requests/{request}` reports stage counts and
  coverage.
- `GET /v2/sites/{site}/search-requests/{request}/results` returns `processing`
  while jobs are queued or leased; after processing it returns ranked evidence.
- `GET /v2/sites/{site}/search-requests/{request}/results/{media}/image` serves
  a crop only when the media belongs to that request and resolves under
  `artifacts/v2_media`.
- `POST /v2/processing/{work}/tracking` and
  `POST /v2/processing/{work}/semantic` publish outputs only for the active,
  unexpired worker attempt. Existing attempt fencing protects against late
  workers.

The semantic work fingerprint includes both the CLIP model and tracking
pipeline fingerprint. Work dependencies connect each semantic job to exactly
the tracking output it consumes, so a changed tracker cannot accidentally
reuse vectors made from another set of tracks.

## Supported behavior and limits

- The first pass searches person crops by common colors and clothing terms
  understood by the M6 prompt parser. It also accepts a generic person query.
- M6's configured location/topology expansion narrows the selected cameras.
  M7 does not yet link identities across cameras or apply travel-time
  transitions; topology-aware cross-camera association is M8.
- Video is sampled at approximately 2 FPS. This is a development setting,
  not a validated production throughput or accuracy setting.
- Results are ranked by cosine similarity. Similarity is not an identity
  probability, and this pass does not claim a calibrated threshold. M6's
  earliest/latest ordering and requested result count are applied after
  selecting each track's best matching observation.
- The current worker caches selected crops in `artifacts/v2_media`; M13 owns
  expiry, quotas and cleanup. Keep the archive and artifact directories
  readable/writable by the local worker.
- A worker must be running for queued work and query text encoding. On this
  development setup it is started with
  `.venv-main\Scripts\python.exe -m scripts.processing.queue_worker`, with
  `API_BASE_URL` pointed at the preview backend. The queue worker launches the
  V2 archive worker using `.venv-worker`. CLIP loads on demand for either new
  semantic jobs or a search over already cached vectors.
- API worker endpoints remain a trusted local-service boundary. Installation
  authentication and permission hardening are M16.

## Verification

The milestone gate was verified against the existing SCOUT sequence-1
frame-derived clips registered by M3. A one-minute scope across 8 cameras
created 16 tracking/semantic jobs; all completed and stored 352 tracks, 3,113
observations and 748 CLIP vectors. Person evidence ranked to the requested 20
results, and the image endpoint returned a JPEG with HTTP 200. A second
request reused all 16 cached work items and still completed text-query
encoding and retrieval. Each camera reported 56 of 60 requested seconds
because the generated clip starts four seconds after the catalogued request
start; the API returned `partial_results` with this coverage gap. Original
dataset images are unchanged. API scope checks, worker attempt fencing, exact
tracking dependencies, and the evidence path boundary are part of the runtime
implementation.
