# Person Map and journey playback

Open a person in Search or the camera grid, choose **Lock person**, then
**Person map**. The lock is scoped to the recording and browser tab. Unlocking
returns to the general graph. The general graph and editor are also available
below the journey while locked.

## Read the map

- The numbers inside the circles identify cameras. Numbers below them identify
  visits in order of start time. A camera can have more than one visit. The
  timeline, player and camera list share the same ordered track keys.
- Gray lines describe the recording's connectivity. Dashed arrows show inferred
  transitions. Dotted amber arrows identify uncertain transitions. Choose a
  saved layout to place cameras on a floor plan. The plan shows camera positions
  without drawing the person's unobserved movement. Changing the layout keeps
  the original membership and timing evidence.
- Hover or focus a visited camera to inspect its visits, times, available crops
  and source links. Click a visit to seek its clip. **Open camera** opens the
  full camera view. Sampled recordings use available frames in that sighting.
- Focus a connector or its numbered button to compare the observed interval
  with the original graph's expected timing. SCOUT travel priors use track
  midpoints. Observed gaps use the end of the previous visit and the beginning
  of the next one. Missing coverage accounts for every earlier camera that
  might still have been observing the person.
- Two consecutive visits may belong to the same predicted group through a
  third track. The map only reports a direct association score for the exact
  pair. Missing links, weak route evidence and unknown timing are uncertain.
  Identity probabilities remain unavailable. A gap means there was no recorded
  sighting in that interval. It does not establish where the person went.

## Play the journey

**Play journey** advances through up to three seconds of source footage per
visit. When continuous video is unavailable, the player can use sampled
recording previews. The active camera, timeline and visit list advance together.
The player briefly displays transitions and skips unavailable clips. Overlapping
visits play sequentially in start order. Playback is a sequence of excerpts,
so its duration differs from elapsed recording time.

**Pause journey** keeps the current position. Choose a specific visit to start
its excerpt again. **Replay journey** starts at the first visit.

## Verification

`web/tests/story_video.py` exercises synthetic camera 0 → 1 → 0 footage, an
uncertain transition, a two-second coverage gap, return seeking at 3.000 s,
floor plan mode and mobile layout. `web/tests/story_live.py` checks the saved
four-camera SCOUT example, including its 12.904-second gap in coverage.
Both run in Chrome against the local web service.
