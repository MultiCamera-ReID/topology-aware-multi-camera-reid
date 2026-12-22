# Recording sessions

Open [Upload videos](http://127.0.0.1:5173/sessions) from Cameras. Use only footage approved for the local academic project. The application is intended for a trusted local machine. Anyone with access to the local API can view and edit drafts.

1. Name the session and replace the suggested current time with the actual local recording start. Select the recording location's time zone. Use UTC with the corresponding UTC time if daylight saving makes a time ambiguous.
2. Drop or browse for up to eight recordings, one per camera. Select **Upload**. Videos transfer in order. Successful uploads stay saved if another file fails. Remove or retry failed files. After a lost connection, reload the draft to check which recordings arrived before resending.
3. Review each preview and rename cameras. A positive offset means the camera started later than the session. For synchronized cameras with the same start, leave offsets at zero. Select **Save session**.
4. Return via **Saved drafts**. Reload to discard unsaved edits or recover from another editor's changes. Removing a recording permanently deletes the video. Historical revisions retain metadata only. Remove all recordings to delete a draft and its history.

Step 04 saves drafts. Processing from a draft and progress tracking follow in Step 05. Existing processed runs stay on Cameras. Use the [native worker](phase_7_api.md) for the current processing workflow.

## Storage and validation

- MP4, MOV, AVI and MKV are accepted. Preview playback depends on browser codec support. H.264 MP4 is a good choice for Chrome. The server checks the container, metadata and first decoded frame. Damage later in the file may still affect processing.
- Default limits are 2 GiB per file, 24 hours, 240 fps and 33,177,600 pixels with neither side above 7680. Compose uses VIDEO_MAX_BYTES and VIDEO_RESERVE_BYTES with a default 1 GiB free space reserve. Nginx independently caps requests at 2 GiB.
- The backend stores generated filenames under data/videos on the host, shared with the worker. Temporary transfers use .incoming. Keep this directory private and back it up with PostgreSQL. Processing artifacts stay read-only to the API.
- Compose applies migration 0003_recordings at backend startup. Existing runs receive session links, and re-encodings reuse their parent's revision. Unknown recording times remain unset. Back up before downgrading, which drops session records and leaves files on disk.
- GET /v1/sessions lists drafts. GET /v1/sessions/{id}/revisions/{revision} returns a saved snapshot. Mutations of an existing draft require the current revision. A stale write returns HTTP 409.

## Verification

Run tests/integration/test_phase7_database.py with pytest against a disposable migrated PostgreSQL database and RUN_DB_INTEGRATION=1. Run web/tests/sessions.py with the local stack running, PyAV, NumPy, Playwright and Chrome installed. It creates and removes a synthetic two-camera draft.
