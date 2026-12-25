# M2 site and camera registration

Use a disposable PostgreSQL database migrated to `0007_archive_features` for local review.
Point the API at that database and start the current React build with the same
origin proxy. Open `/registry` from Cameras. Vite forwards /v2 to port 8077.
The registry assumes a trusted local operator. Multi-user deployment needs the
permissions work in the blueprint.

1. Create a site and confirm its IANA timezone. Create locations from parent
   to child, for example Block A, Ground floor, Reception.
2. Register a physical camera. Select it to rename or relocate it. Historical
   channels refer to its stable ID. The registry is independent of run IDs.
3. Create a manual source for a recorder and reuse its ID for other channels.
   Enter the channel and an absolute start with offset such as
   `2026-01-01T00:00:00+05:30`. End an open assignment before assigning the
   same channel elsewhere. The end is exclusive. Existing recordings constrain it.
4. Retrieve the assignment IDs with GET /v2/sites/{site}. Use the application
   API docs to POST /v2/sites/{site}/recordings with a binding_id, external_key,
   SHA-256 fingerprint, starts_at, ends_at and clock_revision. The caller supplies
   confirmed metadata. The endpoint stores a reference and five-minute intervals.
   Automatic file discovery and reading external content belong to M3.
5. Repeating the same current reference returns the original recording and
   revision IDs. Changed timing requires a new clock revision. A stale retry
   returns 409. The registration transaction serializes changes per site.

## Verification

Run `tests/integration/test_registry_api.py` with RUN_DB_INTEGRATION=1 against
a migrated m1_ fixture. The outer transaction rolls back. Eight synthetic
25-minute references at 10:12 UTC generated 48 clipped intervals, even after
a repeated import. The test exercises cross-site rejection, camera rename,
time conflict detection and assignment closure. The 32-channel registry
constraint test is in tests/integration/test_archive.py.

A local Chrome check served the production bundle through request interception
backed by FastAPI TestClient on a disposable database. Creating a site, a
location, a camera, a source and a channel assignment succeeded. At 375 CSS
pixels the page width was 375. This check bypasses the deployed Nginx proxy.
