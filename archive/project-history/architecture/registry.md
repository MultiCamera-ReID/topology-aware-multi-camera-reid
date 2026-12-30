# M2 site and camera registry

M2 provides the manual administration boundary used before automated source
discovery. It stores site time zones, nested locations, stable physical camera
IDs, recorder adapters, time-bounded channel assignments and confirmed
recording references. It does not connect to a recorder, inspect folders or
read video. Those operations belong to M3 connectors.

## Operator flow

1. Open `/registry` from the local application. Create a site with an IANA time
   zone, then update its name or time zone when needed.
2. Create locations from site level down (for example, Block A, Ground floor,
   Reception). Rename or move a location later. The API rejects cross-site
   parents and moves into the location's own descendant tree.
3. Register each physical camera and assign a location. Renaming or relocating
   a camera preserves its stable ID and its channel history.
4. Create a source record for a recorder or archive adapter. M2 stores its
   adapter label, non-secret settings and an optional credential reference.
   Source edits are available in the UI. Credential references and setting
   values with password, secret or token keys are never returned by the API.
5. Assign the recorder's channel to the camera with an absolute start time and
   optional end time, both including UTC offset. The database rejects
   overlapping assignments for the same source channel. End dates are
   exclusive, and an assignment cannot be ended before a registered recording.
6. Register a recording reference under an assignment. Provide the export or
   recorder key, the media SHA-256, exact start and end with offsets, and a
   clock-revision label. The API records an immutable revision and creates
   clipped five-minute intervals. Repeating an identical registration returns
   the same IDs; conflicting timing or a stale revision returns 409.

Example timestamps: `2026-01-02T10:12:00+05:30` to
`2026-01-02T10:37:00+05:30`. The UI and API do not upload or process this file.
The fingerprint and interval must describe a real, confirmed recording; do not
use a made-up fingerprint outside isolated tests.

## API and validation boundary

The FastAPI routes are under `/v2/sites`. Site, source and location updates use
PUT; location/camera/source registration uses POST; camera/channel assignment
history is explicit and time bounded. IDs are scoped to a site. Source
credential references are write-only in responses: clients receive only a
`secret_configured` boolean. Requests reject unknown fields. Invalid time zones,
naive timestamps, malformed fingerprints, cross-site links, assignment
conflicts, invalid recording intervals and stale revision replays have
structured 4xx responses.

The React page and Nginx route use the same-origin `/v2/sites` path. Vite and
Nginx preserve the full API path; the Nginx location allows only GET, POST and
PUT and limits request bodies. This remains a trusted local operator surface;
authentication and per-user/site authorization are later deployment work.

## Verification

Run `tests/integration/test_registry_api.py` with `RUN_DB_INTEGRATION=1` against
a migrated disposable `m1_` database. The test uses a savepoint and rolls its
site and recordings back. It checks site time-zone edits, location tree cycle
rejection, cross-site isolation, credential redaction, source editing, eight
channels, duplicate assignment rejection, idempotent recording registration,
stale timing rejection, camera rename, assignment end constraints and 48
five-minute intervals for eight 25-minute references.

The integrated web project passes `npm run build`. During M2 completion the
actual Nginx route was checked for a GET, a POST and a blocked method, while the
React route was exercised at desktop and 375-pixel viewport widths. No camera
vendor or recorder integration is claimed: the proxy check used local registry
records, and M3 will add source capability discovery and recording enumeration.

## Exit status

M2 is complete as the manual registry and confirmed-reference layer. M3 can
build folder and recorder discovery against these stable IDs. Production use
still requires a supported local integration path, confirmed camera/channel
mapping, trustworthy timestamps and media fingerprints for each client site.
