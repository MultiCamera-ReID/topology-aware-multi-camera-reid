# Synchronized camera playback

Start Docker Desktop and double-click **Start Cameras.cmd** after [native installation](local_execution_and_api.md). After updating a running installation, close the previous native worker while idle before opening the launcher again. Docker rebuilds do not reload Python in a running native worker.

## Review footage

1. [Upload recordings](recording_sessions.md) and start processing. When the job finishes, open its recording under Cameras. Preview generation runs before final ingestion. Search results remain available if a camera preview fails.
2. Use **Play**, **Pause**, the timeline, ten-second rewind or previous and next frame. Stepping follows the first visible camera with video. Expand a camera to step on that camera's clock. The time above the grid is elapsed time from the earliest available frame. Camera captions show source frame numbers and timestamps including offsets.
3. Select a layout and page through cameras. Expand a camera or use full screen. Playback speeds range from 0.25× to 2×. Hidden pages and cameras are unmounted. Switching browser tabs pauses the session.
4. Toggle boxes, inspect a person or open the indexed search results. The player shows late starts, missing intervals, ended cameras and unavailable recordings separately. For SCOUT, **View recorded samples** switches to the previous review mode when continuous media exists. Samples remain the fallback without video.

## Generate previews for older runs

Use PowerShell at the repository root. The existing scout7 API uses port 8077. Adjust it for another installation.

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8077'
.venv-main/Scripts/python.exe -m scripts.processing.playback --backfill-uploads
```

For the saved SCOUT validation, connect the approved SSD and verify SCOUT_ROOT points to the directory containing images, calibrations and timestamps. Only the registered camera and frame ranges are read. This example selects the saved original on the local stack.

```powershell
$env:API_BASE_URL = 'http://127.0.0.1:8077'
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$run = Invoke-RestMethod "$env:API_BASE_URL/v1/runs?limit=100" |
    ForEach-Object { $_ } |
    Where-Object { $_.payload.mode -eq 'saved' -and $_.status -eq 'completed' } |
    Select-Object -First 1
if ($run) { .venv-main/Scripts/python.exe -m scripts.processing.playback --run $run.id }
```

Refresh Cameras after generation. The same command accepts any original completed run ID. Re-encoded runs reuse their parent's videos and load their own observations. Keep all media and timing files under artifacts/playback private. They are for local academic use and closed faculty demonstrations.

## Timing and verification

The worker writes muted H.264 MP4 previews up to 960 × 540. Each camera has a source frame and timestamp table from tracking. The video starts at its first available timestamp and preserves elapsed microseconds between frames. Missing images, missing timestamps and non-increasing timestamps are skipped. A skipped frame or an interval above 1.6 times the median period creates a visible gap after the normal frame duration. The API checks completion and camera membership, serves byte ranges and limits each overlay request to 64 frames and 8,192 observations. The trusted local deployment has no user accounts. Keep ports on loopback.

Run the browser benchmark with Chrome, Playwright and the main environment installed. It uses eight generated 640 × 360 marker videos at 10 and 20 fps. Use the actual presentation machine for final measurements.

```powershell
$env:PYTHONPATH = '.;artifacts/browser_test'
.venv-main/Scripts/python.exe web/tests/playback.py
```

The local short rehearsal measured 0.20 ms maximum spread between offset-adjusted video clocks during 1× playback, less than 0.01 ms paused clock error, 6.69 MiB JavaScript heap and four dropped frames out of 452 reported by Chrome. Decoded marker pixels were checked separately. Heap excludes browser processes, video buffers and GPU memory. These measurements do not establish full-duration SCOUT performance. Recheck the eight real feeds and total system memory on the presentation machine before demonstration.
