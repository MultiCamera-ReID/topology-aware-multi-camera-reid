# R2 synchronized recorded cameras

[Open the eight-camera preview](http://localhost:5177/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a&day=2026-12-25). Choose **SCOUT Sequence 1 - Eight Camera Playback** in the site list if needed.

## Operator workflow

The Cameras page opens muted and advances from the earliest playable interval on the site day. Selecting a minute sets the clock to that minute. Use Pause all, Play all, Restart or the shared position slider. Select 1, 4 or 8 visible cameras, page through the rest or expand a camera. Returning to the grid keeps the current archive position. The name filter changes which cameras are visible. Coverage retains its minute overlap filter.

Each tile shows its camera, site time, location action, clip viewer and expandable recording intervals. A camera with a gap displays the next playable time. Overlaps require manual clip selection. A failed media load can be retried on its own. The clock continues for other cameras.

Use **Assign location** to choose an existing location, create a new one or clear an assignment. **Rename** edits the shared place for all its cameras. The editor warns before saving a shared rename. Creating a place and assigning it use a single database transaction. The shared playback position survives an edit.

## Local fixture

The local R0/R1 preview uses the database on port 55441, backend on 8004 and UI on 5177. Its ignored Compose override mounts `C:\Users\fayas\SCOUT_sequence_1_MP4` read-only at `/archive/scout_sequence_1_mp4`. The native worker uses the same relative source via `artifacts/r0-preview/worker-archive`. Keep that mount when recreating the preview. Each camera folder contains a Sequence 1 MP4. The original files stay in place.

The eight 1920×1080 H.264 videos each contain 11,960 frames at 10 FPS, lasting 1,196 seconds. Use 25 December 2026, 12:40:04 through 13:00:00 Asia/Kolkata as the **assigned demonstration interval**. These files share a constant frame-index timeline. The synchronized grid follows the catalogue clock. Preserve the original timestamp JSON for physical timing analysis. Sequence 1 footage used interactively here is development evidence. Keep the existing evaluation restrictions on labels and reserved material.

## Playback implementation

The browser derives each player's media offset from the shared clock and that recording's registered start. The clock advances from a monotonic time anchor every 100 ms. The player corrects deviations above 240 ms during playback and 40 ms when paused. At segment changes, grid changes and seeks, unmounted video elements release their sources.

The site-scoped stream endpoint validates the current revision, folder mapping, availability and signature before returning native H.264 MP4. It bounds open-ended byte ranges to 2 MiB per response so a grid can share browser connections. Nginx forwards ranges without buffering the entire file. **480 px** uses 12-second converted video windows and is also used as a fallback for unsupported sources. Converting can introduce buffering at window boundaries. The focused view prefers native playback. The existing playback dialog remains available for individual clip inspection.

## Measurements and checks

Headless Chrome on a Core i5-13500H with 16 logical processors. One short local run in automatic quality with eight original-resolution feeds initially loaded. The table uses time from Play all until all visible videos advanced, maximum simultaneous media time spread sampled 25 times at roughly 200 ms intervals, and aggregate Chrome working set and CPU. CPU is the share of the full machine, excluding backend and Docker. Memory includes the browser and previously loaded media.

| Visible cameras | Ready after Play all | Largest spread | Dropped frames in sample | CPU | Working set |
|---|---:|---:|---:|---:|---:|
| 1 | 0.22 s | 0 s | 0 | 7.47% | 1,024 MiB |
| 4 | 0.25 s | 0.138 s | 0 | 6.03% | 1,221 MiB |
| 8 | 1.28 s | 0.203 s | 0 | 6.81% | 1,523 MiB |

Eight was the largest measured grid. These are short local observations with warm media. Network shares, long sessions, cold loading, different codecs and machines can produce different results.

- Verified eight native feeds, muted autoplay, shared pause, a ten-minute seek, focus, grid return and restart. A second Chrome walkthrough saved a location while playing, assigned it to another camera, renamed it, reloaded and cleared both assignments.
- Injected synthetic recording intervals into Chrome while using the real media endpoints. Checked staggered starts, a gap, adjacent revisions, unavailable footage, a failing stream and recordings crossing both day boundaries.
- The initial eight-feed run timed out on a simultaneous seek with open-ended transfers. The bounded response and non-buffered proxy passed the repeated check. A byte range request returned HTTP 206.
- Verified the web production build and Ruff checks on the changed API modules. Registering these videos queued zero feature jobs.
