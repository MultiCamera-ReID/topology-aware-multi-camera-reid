# Recording sessions

Open [Upload videos](http://127.0.0.1:5173/sessions) from Cameras. Use only footage approved for the local academic project. The application is intended for a trusted local machine. Anyone with access to the local API can view and edit drafts.

1. Name the session and replace the suggested current time with the actual local recording start. Select the recording location's time zone. Use UTC with the corresponding UTC time if daylight saving makes a time ambiguous.
2. Drop or browse for up to eight recordings, one per camera. Select **Upload**. Videos transfer in order. Successful uploads stay saved if another file fails. Remove or retry failed files. After a lost connection, reload the draft to check which recordings arrived before resending.
3. Review each preview and rename cameras. A positive offset means the camera started later than the session. For synchronized cameras with the same start, leave offsets at zero. Select **Save session**.
4. Return via **Saved drafts**. Reload to discard unsaved edits or recover from another editor's changes. Removing a recording permanently deletes the video. Historical revisions retain metadata only. Remove all recordings to delete a draft and its history.

## Start processing

After [native setup](local_execution_and_api.md), start Docker Desktop and double-click **Start Cameras.cmd** in the project root. Keep the launcher window open. It starts the web services and a native worker. It uses the existing scout7 environment when artifacts/phase7.env exists, otherwise it uses .env. Docker Compose alone starts only the web services and database.

1. Finish uploading and save any timing or name edits. Select **Start processing** and confirm. This locks the session revision. Repeating the start request returns the same run.
2. Cameras shows the queue and refreshes about every five seconds. The bar counts completed stages and final database ingestion. Tracking includes person detection and appearance encoding. Association groups tracks. Video jobs skip ground-truth scoring.
3. **Cancel processing** revokes the lease. **Retry processing** resumes the same run from its last saved stage. A hard worker interruption can take up to five minutes for its lease to expire. Restart the launcher if needed. Inspect artifacts/jobs/&lt;run&gt;/&lt;attempt&gt;/worker.log for stage failures. Restore missing or changed files from backup or create a new session for different footage.
4. Check media, search and graph readiness separately. **Search people** opens the indexed tracks in the local review console. Empty footage may finish without searchable tracks. The video graph contains uncalibrated cameras. It does not establish physical routes. Use the [synchronized player](continuous_playback.md) to review footage and inspect detections.

The native worker polls only browser jobs. The existing [manual registration and resume commands](local_execution_and_api.md) remain available. Each uploaded video uses its own frame count and offset. The API uses container frame counts when available and otherwise counts video packets. For unusual containers where packet counts differ from frame counts, remux or convert to constant-frame-rate H.264 MP4 before uploading.

## Storage and validation

- MP4, MOV, AVI and MKV are accepted. Preview playback depends on browser codec support. H.264 MP4 is a good choice for Chrome. The server checks the container, metadata and first decoded frame. Damage later in the file may still affect processing.
- Default limits are 2 GiB per file, 24 hours, 240 fps and 33,177,600 pixels with neither side above 7680. Compose uses VIDEO_MAX_BYTES and VIDEO_RESERVE_BYTES with a default 1 GiB free space reserve. Nginx independently caps requests at 2 GiB.
- The backend stores generated filenames under data/videos on the host, shared with the worker. Temporary transfers use .incoming. Keep this directory private and back it up with PostgreSQL. Processing artifacts stay read-only to the API.
- Compose applies migration 0003_recordings at backend startup. Existing runs receive session links, and re-encodings reuse their parent's revision. Unknown recording times remain unset. Back up before downgrading, which drops session records and leaves files on disk.
- GET /v1/sessions lists drafts. GET /v1/sessions/{id}/revisions/{revision} returns a saved snapshot. Mutations of an existing draft require the current revision. A stale write returns HTTP 409.

## Verification

Run web/tests/processing.py on an isolated stack with a running native queue worker. Set SCOUT_TEST_WEB_URL to the test dashboard and SCOUT_TEST_VIDEO_0 and SCOUT_TEST_VIDEO_1 to short approved clips with detectable people. The test leaves a completed run and its private files in that environment. It checks upload, cancellation, retry, persistence, index readiness and cross-camera gallery navigation.

Run tests/integration/test_descriptor_database.py with pytest against a disposable migrated PostgreSQL database and RUN_DB_INTEGRATION=1. Run web/tests/sessions.py with the local stack running, PyAV, NumPy, Playwright and Chrome installed. It creates and removes a synthetic two-camera draft.
