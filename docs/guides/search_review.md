# Reviewing a search before it runs

In **Search**, describe the person or attach a photo. Use **Set date and time** to enter the site's local time. For an entire day, pick **Full day**. For a short test, choose a suggested recording. Its button explicitly names the camera, time and duration.

**Review search** checks your selection. Only the next Search button runs the investigation. A camera under **Full interval** has the entire requested window available. Under **Partial**, the listed times are the only times included. Cameras under **Unavailable** are skipped. **View gaps** explains the missing intervals. **Change cameras** lets you select a subset and save it for review.

## Local checks on 1 January 2027

Edge used an isolated copy of the eight-camera Sequence 1 site in Asia/Kolkata. At 1366 and 390 CSS pixels the following checks passed without horizontal page overflow.

1. Enter “A person wearing a white shirt” and set both times to midnight on 30 December 2026. Check the immediate error, click Review and confirm focus returns to End with no search plan request.
2. Change End to 00:05. Review shows five minutes and all eight cameras. Change the selection to Camera 0 and save. The action now names that camera.
3. Edit End to 00:30. The single-camera scope remains. The snapshot had 15 minutes available, so the review showed partial coverage. Confirm the actual interval before proceeding.
4. Move both bounds to the next day, 00:00–00:05. Confirm there is no Search action and use the suggested Camera 0 interval. Review again and verify only that camera and the suggested times are included.
5. Review 23:59 on 29 December through 00:05 on 30 December. Choose Full day for 30 December and check the next midnight.

On desktop, submitting the suggested five-minute interval returned matches after retrying. An earlier live attempt reached the server's 50-second encoding timeout while the host was busy. Indexing was paused on the isolated copy for the successful run. This does not establish reliable cold-start latency. Repeat under controlled load before release.

Run `node --test web/search-window.test.mjs` on Node 24 for duration, reversed bounds, the 31-day limit, subsecond intervals and daylight-saving transitions. The backend suite passed 454 tests with five optional skips.

The mobile photo check retained the selected crop and the white-shirt description after correcting equal times. The server returned a combined image and text plan.

**Outstanding operator check.** Ask someone new to the UI to identify included cameras, times and omissions before running a search. Confirm they can correct the end, change cameras and submit without coaching. Record this separately from automated checks.
