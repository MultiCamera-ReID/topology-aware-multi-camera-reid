# Review a person and lock their highlight

Open **Person Search** and choose a person card, or select a detection on **Cameras**. The story shows the representative crop, first and last known timestamps, unique camera count and number of sightings. Times are recording timestamps in seconds. The camera player's main clock shows elapsed time from the first available frame.

## Review sightings

- **Sightings** opens by default. Each recorded track has its own card, including return visits to the same camera. Hover, focus or tap a crop to inspect its frame. Use **Preview sighting** for a track without a crop.
- **Timeline** shows the start order and duration of visits on a common scale. Separate rows keep simultaneous views visible.
- **All detections** pages through the observations of the selected group, 16 at a time. Equal timestamps are ordered by frame and track. Unknown times appear last. Select an observation to load its frame and nearby detections on demand.

The preview shows the selected camera, frame number, timestamp, detector confidence and highlighted person. Play the short clip or select the frame or **Open camera** to seek the player. The preview uses the prepared recording with its frame-to-time mapping. A continuous clip runs for up to three seconds. The box disappears when the track has no matching observation.

With only sampled SCOUT footage, the viewer uses a nearby available frame from the same sighting and shows the displayed sample number. The detector score and timestamp above the image still refer to the requested observation. Missing footage remains marked unavailable. See [continuous playback](continuous_playback.md) for preparing older recordings.

Review **Association evidence** and **Uncertain alternatives** for the selected sighting. The rankings below describe the track that opened the story. Scores are model evidence, not verified identity probabilities. **Use as search anchor** returns to the description form with the camera and visit start filled in.

## Lock and unlock

Choose **Lock person** to highlight the predicted group on all visible cameras, the search card and the timeline. Select a visit in the locked timeline to seek that camera. **Person map** highlights visited cameras and lists their ordered sightings. The schematic uses recorded adjacency and overlap where available. Node positions are illustrative and the lines do not prove travel between cameras.

The lock is stored in this tab's session storage with the run ID. Selecting another run clears it. **Unlock** removes it without writing to the recording, predictions or associations. Back from a camera opened through the search story returns to the story, then to the existing search and filters.

## Verification

With the local stack running and Playwright and Chrome installed, run `python web/tests/story_live.py` against the saved validation recording. It checks Person 237, four visits, simultaneous highlights, detection paging, sample playback, camera seeking, Back, map highlighting, Unlock and a run switch.

Run `web/tests/story_video.py` with the main environment and repository root on PYTHONPATH. It uses synthetic marker videos to verify a repeated visit, a detection without a saved crop, video clip playback and an exact 3.5-second seek. The tests in `tests/unit/test_person_story.py` check ordering and run and identity isolation.
