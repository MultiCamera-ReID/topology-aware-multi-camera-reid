# R7a — Convert SCOUT image sequences to reviewable video

**Purpose:** make timestamped, playable per-camera MP4s from SCOUT's numbered JPEG frames while keeping the source tree untouched and preserving a machine-readable mapping back to source frames. This is an input-preparation step. It does not detect people, create ReID vectors, populate the database, or make searches faster.

## Why the converter follows frame numbers for playback

The local Sequence 2 timestamp file has valid camera timestamps, but many consecutive frames share an identical timestamp. In the available 1,200-frame `cam_0` sample, seven adjacent steps are duplicates. Using those timestamps as video durations would assign zero-duration frames and make playback drop or flash through images. The sequence contains numbered images captured at 10 fps, so the converter uses source-frame-number differences at 10 fps for the MP4 timeline. It stores each original timestamp alongside the video frame in a JSONL sidecar. This keeps frame order and the timestamp evidence available without claiming the timestamp file is strictly monotonic.

If source files are missing, their frame-number gap becomes a longer playback interval. A frame with no timestamp is excluded because the system cannot make a defensible source-time mapping for it. The sidecar lists every included frame and its exact source timestamp. Any future indexing adapter must consume this mapping and must not treat the MP4's elapsed playback time as a replacement for SCOUT's source timestamp.

## Outputs and safety

For each selected camera, the converter creates:

- `sequence_N/cam_X.mp4`: 1920 × 1080 H.264, CRF 18, with one decoded video frame per included source JPEG.
- `sequence_N/cam_X.frames.jsonl`: one row per MP4 frame with media-frame number, media elapsed time, source frame number and original camera timestamp.
- `sequence_N/.cam_X.state.json`: source signature, encoding settings, media and sidecar hashes, and validation results.
- `sequence_N/manifest.json`: accumulated per-camera results, written after each completed camera.

The JPEGs are read-only inputs. Encoding first writes a temporary MP4, decodes it and counts its frames, then atomically publishes it. Each camera is handled serially. A rerun hashes the source frames and checks the existing video and sidecar; matching outputs are reported as `verified-existing`, while changed inputs or outputs are rebuilt. Keep output on a separate volume with adequate free space. Do not place generated MP4s in the source image folders.

## Run it on Windows

Install FFmpeg with its matching FFprobe available on `PATH`. From the repository root, convert one camera:

```powershell
.\.venv-main\Scripts\python.exe -m scripts.data.convert_scout_video `
  --dataset C:\Users\fayas\SCOUT_local `
  --output D:\SCOUT_sequence_2_MP4 `
  --sequence sequence_2 `
  --camera cam_0
```

Repeat `--camera cam_N` to select specific cameras. Omitting every `--camera` converts the camera folders that are both in the audited sequence roster and present below `images\sequence_N`. The command does not need the complete Sequence 2 download: it can process the camera folders currently on disk. `--fps 10` is the default; only change it when verified dataset documentation establishes another rate.

To resume after an interruption, run the same command again. It skips a camera only after checking the source signature and validating the output. A failed or partial camera is not entered as complete in the top-level manifest.

## D1 full-source check

### Local timestamp precheck · 1 January 2027

The local `timestamps_sequence_2.json` (SHA-256 `09a7a9f143e4e04c50b4addd8f4ffc8fddd921f654927d89215c348655addfaf`) contains every frame number from 0 through 11959. Each row has cameras 0, 2 and 5 through 24. All 263,120 timestamps are finite. Within each camera, adjacent frame comparisons found zero backward steps, 4,706 equal pairs and 218 jumps of at least one second. The largest jump was 4.25 seconds on camera 12 from frame 2581 to 2582.

The rehearsal window alone contains 23 jumps of at least one second between frames within 10500–11959. Check those against the sidecars when the drive arrives. Preserve the original timestamps. A clock jump alone cannot establish whether an image is missing. This precheck covers metadata only. Source completeness, media checksums, decoded timing, output space and independent backup remain open.

### Sequence 2 working set

On 2 January 2027 the owner approved proceeding with cameras 0, 2 and 5–23. Camera 24 has timestamps and annotations but no converted MP4, CSV or conversion manifest in the supplied video folder. State the 21-camera scope in every comparison. Keep the complete 22-camera audit pending.

The local copy under `%USERPROFILE%\SCOUT_local` contains the following files.

- `videos\Sequence_2_mp4_final\MP4 videos` holds the 21 full videos (29,481,325,076 bytes) and derived JSONL frame maps. The originals on the HDD are unchanged. The sibling CSV and conversion JSON files are the source of the frame IDs and hashes.
- `staging-verification.json` lists the 142 copied files and their hashes. The MP4 and CSV hashes matched the supplied conversion manifests. All 21 containers had 11,960 video packets at 10 fps and 1,196 seconds of playback. The supplied manifests report full decode checks. The local check also decoded camera 0 independently.
- `rehearsal\recordings` contains only the last 146 seconds of each camera, copied from the keyframe at 1,050 seconds without re-encoding. Each clip has 1,460 packet timestamps from 0 to 145.9 seconds. Add 10,500 to a zero-based clip frame to look up the original source frame. The test site uses 30 December 2026, 00:17:30–00:19:56 Asia/Kolkata as a synthetic playback window. Use the frame maps for capture time comparisons.

The rehearsal server mounts only the clip folder. Keep source frames 0–10499 out of development searches and tuning. Retain the full videos for later evaluation. Original JPEG coverage and independent backup verification remain separate from the converted-file checks.

### When the drive is connected

For a separate drive, point --images at the folder directly containing cam_0, cam_2 and cam_5 through cam_24. Keep --dataset pointed at the local metadata tree. Replace the example drive letters below. Use an empty output location outside the source tree with sufficient space. The camera 0 pilot extrapolates to about 29 GB across 22 cameras. Other scenes can be larger. Allow headroom and reserve additional space for indexing.

    $python = '.\.venv-main\Scripts\python.exe'
    $meta = 'C:\Users\fayas\SCOUT_local'
    $images = 'G:\SCOUT\images\sequence_2'
    $out = 'H:\SCOUT_MP4'
    & $python -m scripts.data.check_scout_sources --dataset $meta --images $images
    if ($LASTEXITCODE -ne 0) { throw 'Review incomplete source inventory' }
    & $python -m scripts.data.convert_scout_video --dataset $meta --images $images --sequence sequence_2 --output $out
    if ($LASTEXITCODE -ne 0) { throw 'Conversion incomplete' }
    & $python -m scripts.data.audit_scout_archive "$out\sequence_2" --full
    if ($LASTEXITCODE -ne 0) { throw 'Review archive audit' }

The inventory checks names, nonempty files, timed coverage and clock order. It does not decode images or verify a backup. Review unexpected folders and untimed frames separately. The converter hashes timed JPEGs and validates decoded MP4s. Preserve the original archive, timestamps, calibration, annotations, manifest, state files and frame maps. Verify the backup independently before considering storage cleanup.

## Corrected timing pilot

The original JPEG demuxer used 25 Hz clock ticks. Setting each JPEG input to the requested playback rate removed 20 ms rounding errors. A fresh camera 0 run on source frames 10500 through 11699 produced 1,200 frames, 120.000 seconds, 1920 by 1080, 10 fps and zero maximum playback timestamp error. Seven repeated capture timestamps and one clock jump remain in the source mapping. This is sample evidence only. Older files are rebuilt when the encoding profile changes. Use a separate destination to retain earlier previews.

## Earlier local sample

The converter was run on the locally available `SCOUT_local\images\sequence_2\cam_0` frames `10500`–`11699`:

| Check | Result |
|---|---:|
| Source JPEGs and MP4-decoded frames | 1,200 and 1,200 |
| Resolution | 1920 × 1080 |
| Playback duration | 119.96 seconds (about 2 minutes at 10 fps) |
| Duplicate source-timestamp steps retained in the map | 7 |
| MP4 size | 139,641,932 bytes (about 133 MiB) |
| MP4 and sidecar SHA-256 | Recorded in the generated state and manifest |

These are preparation measurements, not an indexing benchmark. A rough linear estimate at the same CRF is about 30–31 GB for 22 cameras × 19 minutes 56 seconds; actual output varies with scene content. Check destination free space before full conversion. The sample measures neither GPU/CPU inference time nor vector-database growth.

The generated local preview is under the ignored path `artifacts/r7a-sequence-2-preview/sequence_2/`. It is a development artifact and is not committed.

## R7a completion boundary

R7a provides a repeatable per-camera conversion utility, timestamp sidecars, integrity checks and a real local sample. It does not claim that the incomplete local camera subset is the full showcase. R7 still needs the verified 22-camera Sequence 2 source set, disk-capacity confirmation, full conversion, playback/synchronization review, and then a separately measured pre-indexing run. Continue to keep Sequence 1 fine-tuning and held-out partitions separate as described in the [SCOUT data plan](scout_dataset_split.md) and [fine-tuning guide](scout_clipreid_training_plan.md).
