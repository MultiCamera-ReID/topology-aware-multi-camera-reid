# PersonReId R1 archive installation and setup

**Implemented and verified for mounted folders.** Open the [R1 installation preview](http://localhost:5177/registry?site=2e2f2e46-6bc4-4720-99e1-04a65fdd6d1b). The [R1 footage view](http://localhost:5177/?site=2e2f2e46-6bc4-4720-99e1-04a65fdd6d1b&day=2026-12-25) opens the registered second day.

## Connect and review

1. Create or select a site and confirm its time zone. Add locations for camera assignment.
2. In **Connect an archive folder**, enter the server mount. The default `auto` mode recognizes common timestamped filenames and time-only names inside dated folders. A custom filename format applies to every file on that source. The scan shows camera mappings, recording times and any ambiguity before changing the catalogue.
3. Review up to 100 videos per page. Select an existing camera to preserve its ID if a recorder or directory moves. For a new camera, edit its name and select a location. Preview a frame and duration. A file with conflicting or missing timing needs an explicit start with a UTC offset.
4. Submit selected videos. Registration continues in the background. The progress list survives page reloads and backend restarts. A batch waiting for the root to return retains its place. A corrupt or overlapping recording receives a file-specific error. Rescan after correcting a problem. Previously registered files and existing camera names remain visible.
5. Under **Connected folders**, choose **Check worker access** to verify that the native worker reads the same registered file as the backend. The check reports a mismatch, success or timeout. Check playback in Cameras and follow the existing handoffs to Camera map, background processing and Storage. The visual graph editor belongs to R4.

Both `NVR-A/CH01/2026-12-24/090000.mp4` and `NVR-A/2026/12/24/CH01/090000.mp4` produce camera key `NVR-A/CH01`. Dates may appear before or after a camera path. Supported folder forms include `YYYY-MM-DD`, `YYYYMMDD` and `YYYY/MM/DD`. The full non-date path distinguishes recorders with identical channel numbers. The source time zone and format are saved. A unique match between a parent path and a known location is suggested for a new camera.

## Discover later recordings

Turn on **Automatically register new files** for a connected folder. Discovery resumes from a persisted cursor and checks in bounded batches. An unchanged source is revisited after about a minute, plus time to scan large catalogues. A new file should be placed under its final name only after the recorder has finished writing it. The scheduler also requires it to have settled for at least 60 seconds and checks size and timestamp during registration.

A known camera and a clear time allow automatic registration. Unknown cameras, timestamp conflicts, unreadable files and modified recordings remain for operator review. A missing mount appears as unavailable and is retried. Use **Check registered files** to distinguish individual files that have gone missing or changed when the root is readable. Reconciliation preserves catalogue history. Registration does not run AI. An active indexing schedule or a confirmed search can process new segments.

## Verification

- The isolated R0 preview upgraded to `0015_guided_archive`. Its R1 test sites use copied local development clips.
- Scanned date-first and camera-first layouts, with matching channel numbers under two recorders. Verified paging, a manual start override, an invalid video, stable camera IDs, search scope and MP4 playback.
- Confirmed the native worker read the same registered file. Automatic discovery imported a new clip for a known camera, flagged an unknown channel and recovered after the root was disconnected and restored.
- Chrome completed a rescan, registered an additional video, showed the saved worker result and played the archive. The Setup panel stayed mounted once after the camera list refreshed.
- A waiting registration survived a backend restart with the source offline. It continued once after reconnection. Registration alone produced zero completed or queued AI jobs.
- Eleven focused unit tests passed, along with the production web build and lint checks. Unit cases cover both folder orders, nested dates, daylight saving ambiguity, conflicting time evidence and continuation when a scan cursor file disappears.

The scope is a local folder or mounted share with a known naming convention. Recorder-specific APIs and packaging remain planned separately. The worker check samples one registered file per connected source.
