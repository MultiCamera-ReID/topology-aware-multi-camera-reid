# M3 local archive discovery

M3's supported onboarding path is a local folder or read-only mounted share
containing operator-mapped standard video exports. A viewer web login by itself
still provides no programmatic access. Recorder APIs and ONVIF require a
capability-tested adapter and remain outside this completed local-file scope.

## Local setup

For Docker Compose, set `ARCHIVE_HOST_ROOT` in `.env` to the host folder that
contains the permitted archive. Compose mounts it read-only at `/archive` in
the backend. A source root must be an absolute path inside that mount, such as
`/archive/BuildingA`. On a native backend, set `ARCHIVE_ROOT` to the equivalent
operator-approved root. The API rejects source roots outside the server mount.

Create a source with adapter `local-folder`, an absolute `root`, a
`channel_paths` object and an optional filename time format. Example:

```json
{
  "adapter": "local-folder",
  "settings": {
    "root": "/archive/BuildingA",
    "channel_paths": {
      "1": "NVR/Camera01",
      "2": "NVR/Camera02"
    },
    "filename_time_format": "%Y%m%d_%H%M%S"
  }
}
```

The folder mapping keys must match M2 recorder channel names. Each value is a
relative directory below the source root. Channel folders must be unique and
must resolve within the mounted root. The API validates the root is inside the
server's allowed mount and rejects absolute or parent-traversing channel paths.
The configured format is applied to the
filename stem. Do not use file modification time as recording time. If names
do not carry a trustworthy time, discovery marks time unknown and the operator
must enter a timestamp with an explicit UTC offset during import. Ambiguous or
nonexistent local times at daylight-saving transitions require manual review.

## Scan and import behaviour

`POST /v2/sites/{site}/sources/{source}/discovery` enumerates supported video
extensions below the configured channel folders. It returns relative paths,
file sizes, scan signatures, parsed filename times and channel mapping status.
It also marks paths already registered for that source. It does not open or
hash video files, copy media, or start inference. Scans cap at 5,000 files per
response and use a stable channel/path cursor to load further pages without
holding the whole archive inventory in memory. The registry imports selected
files sequentially, one transaction per file, and reports progress. If the
browser closes, committed recordings remain and a new scan skips unchanged
files.

The UI can request a first-frame preview for one listed file. The backend
decodes only that frame and returns a small JPEG plus codec, dimensions and
duration where available. The preview is transient and is not written to the
archive database or media cache. The scan signature is checked again before
preview and import so a replaced file requires a fresh scan.

The operator can select a candidate and call
`POST /v2/sites/{site}/sources/{source}/discovery/import` with its channel and
relative path plus the observed size and modification signature from the scan.
The server checks that it belongs to that channel folder,
streams a SHA-256, probes one video stream through PyAV, and verifies the file
did not change during inspection. It derives the end from decoded container or
stream duration. It checks that a current M2 channel assignment covers the
whole interval, then creates an immutable archive recording revision and
five-minute catalogue intervals. The original file stays at the source.
Repeating an unchanged import returns the existing IDs. A changed fingerprint
or clock mapping creates a revision; a stale conflicting retry returns 409.

Migration `0008_archive_discovery` adds `archive_source_files`. It records the
last accepted size, filesystem signature, content fingerprint and archive
revision per source-relative path. Unchanged signatures are skipped. A changed
signature is presented for review and re-import; if the content hash is still
the same, the existing immutable recording revision is reused and only the
observed file signature is refreshed. A changed content hash activates a new
recording revision and replaces its current catalogue coverage.

`POST /v2/sites/{site}/sources/{source}/discovery/reconcile` checks previously
registered paths in pages using filesystem metadata only. It reports missing,
changed and superseded files without deleting data or marking availability
based on one scan. A disconnected share and a deleted file need operator
distinction.

The scan's `modified_ns` value is only a change-detection hint. It is never
used to infer event time. Hashing is intentionally delayed until a candidate is
selected because hashing every multi-day archive on every scan would read the
entire archive repeatedly. The API keeps paths relative in discovery results
and rejects traversal and roots outside the configured server mount. The
Compose mount is read-only.

## Current limits

- Filename timestamps use one configured `strptime` format for the filename
  stem. More layouts need explicit parsers and fixtures before support is
  claimed.
- Operators provide channel-to-folder mappings. Automatic folder guessing is
  intentionally avoided because NVR exports commonly contain unrelated trees.
- The scanner currently handles local folders and mounted network shares only.
  Recorder SDK, ONVIF, SFTP and cloud object-store adapters are not claimed;
  add one after an authorized client capability test identifies its protocol.
- M3 catalogues and verifies video metadata; it does not decode frames for
  search, produce appearance or semantic vectors, or schedule indexing. Those
  are later milestones.
- The local registry is still a trusted operator surface. Authentication and
  per-user camera permissions remain deployment work.

## Verification

`tests/unit/test_archive_discovery.py` uses a generated one-second MPEG-4 file
to verify folder mapping, filename-time parsing, daylight-saving ambiguity,
safe-root checks, SHA-256 and video metadata. The disposable integration test
creates a site, source, camera and channel assignment, scans the generated
fixture, verifies stale scan signatures, previews one frame, imports it twice,
and checks one stable revision with one current catalogue interval. It then
updates the file signature without changing content and checks that an import
refreshes the signature without creating a false content revision. Replacing
the content at the same path creates a second revision and supersedes the first.
Removing that file appears in the missing list without deleting its catalogue
evidence. It does not write to the live database or copy the file.

During development the actual user-provided SCOUT frames were also exercised:
50 sequential JPEGs from `images/sequence_1/cam_0`, encoded at their documented
10 FPS into a temporary five-second MP4. The probe reported MPEG-4, 1920x1080,
10 FPS and 5,000,000 microseconds; preview and catalogue registration passed.
The temporary MP4 was removed and the source dataset was not changed. SCOUT's
timestamp files provide synchronized time-of-day values but no calendar date,
so this test used an explicitly synthetic UTC anchor rather than inferring an
archive date.

To make another bounded frame clip for local testing:

```powershell
python -m scripts.processing.frame_video_fixture `
  --camera-dir C:\Users\fayas\SCOUT_local\images\sequence_1\cam_0 `
  --output "$env:TEMP\scout-camera0-test.mp4" `
  --start-frame 0 --frame-count 50 --fps 10
```

The helper refuses to overwrite an existing output and reads contiguous
`image_N.jpg` frames without changing them.

To run the integration test, set `RUN_DB_INTEGRATION=1` and point the
application settings at a migrated disposable `m1_` database at Alembic head
`0008_archive_discovery`. The test sets
`ARCHIVE_ROOT` to its own temporary directory and rolls its DB transaction
back. Existing Nginx `/v2/sites` policy allows the POST discovery and import
routes.
