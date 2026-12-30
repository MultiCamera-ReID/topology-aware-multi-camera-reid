# R8h local rehearsal

28 December 2026 · projectV2 · working tree based on 890f570

## Browser and service results

| Check | Observed outcome |
|---|---|
| Eight real Sequence 1 cameras | Edge displayed cameras 0–7. After restart, play and pause, all eight video elements had decoded data, finished seeking and were within 100 ms of the seek bar. This samples the player positions. Actual source-clock alignment still requires the full archive check. |
| Simulated wall | Channels 0, 2 and 5–24 appeared on pages of 8, 8 and 6. The paused clock held across pages. Camera 24 showed a gap for its simulated 30-second late start and became available after seeking. |
| Location filtering | Added a location selector to Cameras and Coverage. A test gate returned cameras 0, 12 and 24 in both views. Combining the name and location filters returned 24 alone and then an empty selection for Unassigned. |
| Indexing selection | Captured browser pause payloads without forwarding them. Verified the exact first eight IDs, first and last pages together, filtered IDs 10–19 and all 22 IDs. The isolated API also included every registered simulated channel in an unrestricted search plan. |
| Pause and resume | Paused one isolated camera, checked searchable seconds and other cameras, searched while paused and restored the original state. |
| Map and work queue | The same query returned evidence with the map off and with revision 1 enabled. Retrying the same submission key returned the original request. Disabling the map invalidated a pending plan with HTTP 409. All 24 feature job IDs and their attempt counts matched before and after. |
| Review and export | The eight-camera search saved a trial acceptance and rejection, downloaded PNG and PDF and restored the same decisions and timeline through History. The isolated rehearsal covered partial coverage, repeated visits, a Storage detour, undo, playback, a missing clip, retry, map-off review and mobile navigation. |

## Search timing

Used the [R7e interval and query set](scout_showcase_rehearsal.md) on 25 December from 12:55 to 12:57 Asia/Kolkata. The browser clock runs from submission to display of the first decoded match. Each benchmark excludes a warm-up and includes 30 searches. The local site had 96 feature jobs and 61 summed attempts before and after the rehearsal and both benchmarks.

| Eight-camera browser run | Median | p95 |
|---|---:|---:|
| Previous R7d | 2.112 s | 4.699 s |
| R8h with overlapping wall checks | 2.820 s | 5.192 s |
| R8h repeat without the wall test | 2.357 s | 3.035 s |

The first run exceeded the proposed five-second p95 target. The repeat passed. Workload varied across runs, so repeat the concurrent playback case during full-site testing before promising a response time. The single R7e red-shirt rehearsal returned 20 matches in 3.244 seconds versus the earlier 1.491 seconds.

The isolated 12-second fixture measured submission through the results API. First run times were 6.120 seconds off and 0.898 seconds pinned. A warm repeat measured 0.943 and 0.917 seconds respectively. These pairs cover the two execution paths. A controlled comparison would require repeated, alternating trials under equal load.

## Reproduction

Use Edge and Playwright with the eight-camera preview on port 5177, its local worker and the disposable R8g setup on port 5192 with API 8052. The isolated text worker must serve that API. An absent worker previously caused the Lock person wait to time out. Starting the text worker resolved the timeout.

1. Run [the wall check](../../../scripts/processing/camera_wall_layout_browser.py) with Python. It reads local clips and intercepts the simulated camera data and pause requests in the browser.
2. Run `python -m scripts.processing.archive_showcase_rehearsal` and `python -m scripts.processing.indexed_archive_browser`. Both add trial history. The first also saves a reviewed journey. Exclude trial decisions from identity evaluation.
3. Run [the isolated rehearsal](../scripts/operator_workflow_rehearsal.py) with Python. It uses the disposable R8g fixture and PostgreSQL container, creates a simulated site if needed and temporarily changes the fixture's pause and map settings. Keep other writers off that site during the run.
4. Run `python scripts/processing/journey_review_browser.py --fixture artifacts/r8c-isolated/r8g-data.json --output artifacts/r8h/updated` against the isolated site.

Local evidence directories are `artifacts/r7e/20261227T220834Z`, `artifacts/r7d/20261228-033858`, `artifacts/r7d/20261228-034216`, `artifacts/r7e/20261227T222025Z` and `artifacts/r8h/final`. The local fixture and results are machine-specific.

## First-time operator

The owner reported help was needed on four of six tasks. Pausing one camera and finding the storage limit were the two tasks without reported difficulty.

| Needed help | Change | Browser retest |
|---|---|---|
| Connect a folder | Removed both shortcut lists. Put folder browsing first and Scan beside the path. Moved site administration below indexing. | In the isolated walkthrough, selected the sample folder and reached review with three videos at both widths. |
| Understand searchable footage | Show ready and total duration, explain playback while waiting and link to searchable times in Coverage. | Opened the linked coverage interval and checked its Searchable label. |
| Identify the active map | Show search status beside the map title, including the pinned version when enabled. | Verified the off state was in the first viewport. |
| Export a journey | Put export beside the locked sighting and explain how to enable it. | Repeated R7e with 20 results in 2.546 seconds, saved the review, downloaded PNG and PDF and reopened the timeline. Repeated the isolated desktop and mobile journey regression. |

Both web builds passed. Browser checks used Edge at 1366 × 768 and 390 × 844 for folder selection, coverage and map status. Python unit tests recorded 139 passes and three skips for optional dependencies and weights.

The [workspace regression](../../../scripts/processing/workspace_navigation_browser.py) passed at 1440 and 390 pixels after correcting the mobile test to select Timeline before checking its contents.

**First retest.** The owner identified the remaining difficulty as finding how to lock a result and print the journey. The second revision brings a submitted search into view, highlights the lock action and moves score details out of the way.

### From a match to a printout

1. Open Search or a completed search in History. Play the clip and select **Lock person** on the relevant result.
2. Check dates and cameras. Choose **Review indexed coverage**, inspect gaps and select **Find further sightings**.
3. Use **Review next sighting** to open the clip. Choose **Accept sighting** for each visit to include. Check the reviewed route and select **Save reviewed journey**.
4. Choose **Print or export journey** and **Print journey**. The preview also offers PNG and PDF. Only the reference and accepted visits form the printed route. A single reference produces a single visit. The report identifies unsaved work and gaps.

**Verification.** The revised eight-camera rehearsal returned 20 matches in 2.621 seconds and saved the review under `artifacts/r7e/20261227T222642Z`. The isolated browser test invoked the print handler with a substitute for the system dialog, checked the print-only content and generated an A4 PDF under `artifacts/r8h/print`. Visual inspection confirmed the map, ordered visits, coverage and gaps. A separate print-layout simulation appended 100 test rows and produced four pages including the last row and coverage. The mobile preview fit a 390-pixel viewport. Physical printer output remains untested.

**R8h-local accepted · 28 December 2026.** The owner confirmed that the operator could independently lock a person, add a visit and reach print preview on the revised interface. This closes the local walkthrough. Full Sequence 2 verification remains scheduled for R8h-full.
