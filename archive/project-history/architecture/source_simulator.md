# M14 recording-source and fault simulator

M14 adds a repeatable filesystem simulator for local-folder archives. It
converts a short sample from the eight SCOUT image sequences into eight local
test clips, copies those clips into 32 mapped camera folders, and runs the
same `scan_folder` and `inspect_video` functions used by archive discovery.
The source dataset remains read-only. The simulation creates its archive in a
temporary directory and removes that directory after printing its JSON report.

## Run the simulation

From the repository root, run:

```powershell
.\.venv-main\Scripts\python.exe -m scripts.evaluation.archive_source_faults `
  --dataset-root C:\Users\fayas\SCOUT_local
```

The default reads the first 20 frames from cameras 0–7 of `sequence_1` at 10
FPS. Without those folders, it uses eight generated test clips. Add
`--synthetic-only` to choose that path explicitly. Add `--output-root` with a
new or empty folder to keep the simulated archive for inspection; the script
refuses to write into a non-empty folder.

## Simulated scenarios

The report checks that:

- 32 channel folders are found through five pages, and an unchanged rescan
  returns the same paths.
- Adding a clip increases the inventory from 32 to 33.
- Adding an exact copy increases it to 34; both paths retain the same SHA-256.
  Discovery intentionally does not collapse different source paths by content.
- Replacing a clip at its original path changes both the filesystem signature
  and content fingerprint.
- Removing a clip lowers the inventory to 33 without implying that its database
  recording should be deleted or marked unavailable.
- Moving one configured channel folder offline produces a clear discovery
  failure. Restoring the folder makes it discoverable again.
- A corrupt video is listed by the metadata-only scan but rejected when an
  operator selects it for video inspection.

The M3 disposable API integration already verifies repeated import idempotency,
stale scan-signature rejection, changed-content revisions, and that a missing
source file is reported without deleting its catalogue evidence. M14's
simulator exercises source-folder changes without connecting to or writing to
the preview database.

## Local result

On 2026-12-26, the simulator used 8 clips made from the local SCOUT frames and
32 copied channel files. The initial inventory contained 32 candidates across
5 pages and took 0.2884 seconds on this development machine. Growth, duplicate
content, replacement, missing-file, disconnect/reconnect and corrupt-video
checks all passed. The test used synthetic calendar timestamps in filenames;
the SCOUT frame timestamps do not supply an archive calendar date.

This is a catalogue and fault-handling check. Reusing eight clips under 32
channel names is not a 32-camera Re-ID accuracy experiment, a decode-throughput
benchmark, or a live recorder compatibility test. M17 owns the controlled
accuracy and resource measurements. Proprietary NVR/API compatibility still
requires a separately authorized adapter test.
