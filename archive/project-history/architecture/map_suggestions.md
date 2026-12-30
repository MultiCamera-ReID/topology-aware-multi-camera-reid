# R6b — Generate a camera map from indexed footage

Open **Camera map → Generate camera map**. Choose an archive time range and 2–24 cameras. Check the synchronization box only if the selected cameras shared a verified clock during that period. **Review generation** shows indexed and missing time per camera, eligible samples, the comparison estimate, storage estimates and free space on the evidence volume. Confirm with **Generate suggestions**.

Pause, resume or cancel from the same screen. Controls apply between camera pairs. Progress survives a service restart because each finished pair and its progress counter are committed together. A new review is needed if any required indexed work or model version changes. An unstarted review expires after ten minutes. Started runs and their reports expire after seven days. A site can have one queued, running or paused run.

Review suggestions for a travel direction or overlapping views. Each suggestion includes its supporting intervals and up to three examples with archive playback where available. Add the connections you accept to the map draft, then use **Review changes** and **Publish map**. Existing connections and camera positions are preserved when adding suggestions. Unsupported cameras get no inferred connections. The generator uses no scores from the current map and infers no physical coordinates.

## Evidence and resource bounds

- Reuse the site's completed searchable index. Compare tracks only when their appearance model and preprocessing match. Choose at most 192 tracks per camera from consecutive chronological buckets. A 24-camera run has up to 276 camera pairs and about 10.2 million initial comparisons. Tracks may be excluded during processing when observations or feature vectors fail quality checks.
- Require mutual best appearance matches at cosine similarity 0.90 or higher, with a 0.035 margin over the runner-up. Require at least three sufficiently confident timestamped observations. Both cameras must have compatible recorded clock revisions and the operator must confirm synchronization.
- Simultaneous observations can support overlap. A later appearance within 120 seconds can support travel in a direction. Reject ambiguous groups and skip a direct transition when a matching intermediate sighting supports a longer route. Require support across at least three 30-second windows. Estimate lower, typical and upper travel times from the 5th, 50th and 95th percentiles of those observations.
- Store compact pair checkpoints and retain the completed summary with existing evidence references. Archive video, crops and embedding data are reused. The work estimate covers candidate comparisons and approximate database work. Free space is measured on the evidence volume. The application database might use a separate volume. Retention can make a saved example unavailable.
- Each connection is labelled experimental and high uncertainty. Separate time windows measure repeated evidence. Independent review is needed to establish distinct people, physical adjacency and map completeness.

## Verification

Tested with the local SCOUT Sequence 1 eight-camera archive on 25 December 2026, Asia/Kolkata time.

| Check | Result |
|---|---|
| Partial coverage, 12:44–12:51 | One camera had 420 seconds indexed, one had 360 and six had 300. The review showed the missing ranges and estimated up to 920,326 comparisons. |
| Clock verification unchecked | Finished 28 pairs and 112,192 eligible comparisons in about 17 seconds after resume. Suppressed 11 mutual matches on clock verification. |
| Clock checkbox enabled for a separate workflow test | Finished 28 pairs and 115,557 eligible comparisons in about 17 seconds. Five candidate routes fell below the support threshold, and no connections were proposed. The checkbox exercised the algorithm branch. Synchronization in the real dataset remains unverified. |
| No footage in the selected window | Review showed coverage gaps and disabled generation. |
| Operational controls | Verified pause, stable progress while paused, resume, cancel and rejection of a second active run. On-demand feature job count stayed at 78 and the published map stayed at revision 0 during the API test. |
| Backend restart | Paused after one pair, restarted the backend, confirmed the same progress and resumed to all 28 pairs. |
| Known examples | Unit fixtures recovered the expected directed transition and overlap, suppressed similar-appearance ambiguity and bad clocks, and rejected repeated same-window votes and intermediate-camera shortcuts. |
| Draft review in Chrome | A fixture report exercised evidence controls, adding a connection to the draft, duplicate protection and the publish-review screen. The server's published map stayed at revision 0. |

Real-world link precision and recall are pending. The eight-camera run establishes runtime and conservative behavior on partial data. A release evaluation needs independently reviewed camera transitions, overlapping views, clock alignment and negative pairs. **R6c** covers optional updates as new footage is indexed.
