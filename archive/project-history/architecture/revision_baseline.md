# PersonReId R0 baseline and handoff

R0 starts from M15 commit `91d82ff` on `projectV2`. The [revised plan](../../../docs/architecture/archive_platform_implementation_plan.md) defines the product changes.

| Local service | Address |
|---|---|
| R0 PersonReId | [Browser preview](http://localhost:5177/) |
| R0 API | http://localhost:8004 |
| M15 comparison | [Original preview](http://localhost:5176/) |

## Restore and verification

The R0 Compose project, `personreid-r0`, restored a PostgreSQL dump of `m1_m5_preview` into its own database, `personreid_r0`. Both use migration `0014_archive_cache_policy`. The API and separate CPU worker share the copied evidence directory. The backend mounts the same original archive read-only. The R0 database, media and writable video directory are isolated from M15. The private backup and preview settings are under `artifacts/r0-preview/`.

| Check | Result |
|---|---|
| Baseline and restored archive | Eight usable recordings on 2026-12-25 in Asia/Kolkata. Camera 0–7 timing is 12:40:04–12:41:04. Graph revision 1, 24 completed jobs and 17 saved investigations. |
| Playback | Both previews returned a two-second MP4 for the same registered clip, 157,679 bytes each. |
| Restored search | Request `6d3510cd-5d2f-47c9-826f-87a6acc19d66` returned 20 matches and partial coverage. Its first crop returned HTTP 200 as JPEG. |
| Browser | Headless Chrome rendered eight Cameras cards at 1440px, eight Coverage rows at 420px and 17 History entries at 1440px. PersonReId and all seven current navigation destinations were present. The Legacy recordings shortcut was absent. |
| Build | TypeScript and Vite production build completed. The web, API and database containers were healthy. |
| Container memory sample | Web 13 MiB, API 194 MiB and database 126 MiB. This snapshot excludes the native worker, browser and inference peaks. |

The stored model fingerprints are `e1665ced2b955eb4e9f42435b1e2c55cf3d226560981051d06bcc730f31a380f` for 512-dimensional semantic vectors and `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` for 1,280-dimensional appearance vectors. Future comparisons should record the model, recording and topology revisions along with workload measurements.

## Shared workflow decisions

Use the registered site and stable camera and location IDs across Setup, Cameras, Search and Camera map. Use absolute timestamps for coverage, playback and queries. Display the site time zone and keep file clocks and recording revisions traceable. A journey should retain the graph revision and compatible appearance model used for comparison.

The intended interface progresses from archive setup and camera review to time and location selection, result playback, reference selection, journey review and optional export. Use the shared V2 navigation and familiar form controls as each screen lands. Remove the legacy shortcut while retaining the older tools at their existing routes.

For M16 design, installers configure sources, operators search and review footage, and authorized users publish maps or export reviewed results. These are capability boundaries for later implementation. This preview is a local rehearsal using the existing trusted setup.

Use the existing [Sequence 1 pilot partition](../../../docs/guides/clipreid_finetuning.md#3-locked-split-for-this-experiment) for development and model preparation. Keep previously used M8 and M11 footage as development evidence. Reserve the held-out material for scoring after the release build and evaluation settings are fixed. Sequence 2 remains the separate showcase. The full-corpus manifest and camera coverage check belong to the stage where those files are needed.

## R1 starting point

Use an isolated development folder to prove one archive-root registration flow. Start with a consistent camera-folder pattern and clock rule, then add an ambiguous mapping and a second date. Success means the installer can review the inferred mapping, play the resulting footage and rescan without duplicating registrations.
