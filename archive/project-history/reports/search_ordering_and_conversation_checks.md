# R11g ordering and conversation checks

Local verification used the isolated Sequence 1 site, cameras 0 through 7, 25 December 2026, Asia/Kolkata. The [frozen audit](SEARCH_PROMPT_AUDIT.md) supplies the original prompts. The replay exercised the raw text turns through the API, supplied missing time selections, and tested selected flows in Edge. It did not repeat every visual or identity judgement from the original audit.

## Ordering

Relevance comes first across all segment slices. For chronological searches each input contributes up to 768 tracks. The provisional cosine cutoff retains scores within 0.05 of that input's best score. Mixed results use reciprocal rank fusion and retain up to 768 tracks scoring at least 80% of the best fused score. Results are then ordered by observation time, decreasing similarity and stable track ID. The requested limit is applied last. These heuristics need labelled calibration. A weak best match can still admit weak results. Results do not establish a person's first or last actual visit.

One observation represents a camera-local track. Repeated appearances may belong to the same person. Per-camera first sightings, deduplication across tracks and visit counts give an explicit limitation. These cover SEARCH-123, 124, 126, 129 and 132. Existing saved results retain their original order.

SEARCH-131 counted 302 distinct Camera 2 tracks overlapping 12:40 to 12:50. An independent query joined the current available recordings to completed tracking work and counted distinct overlapping track IDs using the equivalent UTC interval 07:10 to 07:20. It also returned 302. SEARCH-133 compared all cameras over 12:45 to 12:50, with 1,562 tracks total and Camera 0 leading. This measures recorded activity over the whole interval. It cannot measure simultaneous occupancy.

## Conversation replay

A ready plan still needs explicit submission. Clarification, refusal and statistic responses have no executable search button. A reduced plan needs a fresh supported-details review. The review history keeps up to ten prior steps in the open workspace. Changing the photo clears that history. A page reload requires a new photo.

| CONV | Observed steps |
|---|---|
| 001 | Missing time prompted clarification. After time selection the camera scope went from all to 2 to 2 and 5. Earliest three retained both cameras. |
| 002 | Red backpack was refused. Actually, red shirt restored a usable plan for Camera 4. Removing the restriction selected eight cameras. |
| 003 | Photo only, journey question refused with lock guidance, after 12:45 retained the photo. Two Back actions restored the original review in Edge. The detector response was stubbed to return zero boxes. Upload, selection and review used the real API. |
| 004 | The full window narrowed to 12:49 through 12:51. Top five retained the new window. |
| 005 | Staircase selected 0, adding 2 kept both, excluding Staircase left 2. |
| 006 | Approved omission of the bag. Switching to black hoodie with white pants retained both garments through latest ordering. |
| 007 | Missing date prompted clarification. After time selection the Camera 7 count returned a statistics report. Edge showed no stale person submit action and Back restored the prior review. |
| 008 | Photo plus text, Camera 7 refinement, then a separate text-only request without the photo reference. |
| 009 | Weapon question refused. Latest Camera 4 follow-up recovered the preceding valid plan. |
| 010 | Excluding the only camera requested clarification. |
| 011 | Edge opened a searchable interval from Coverage. Earliest three preserved the selected camera and time. Browser Back returned to Coverage. |
| 012 | Unknown East Wing required clarification. Staircase correction resolved Camera 0. |
| 013 | Widening restored 12:40:04 through 13:00. |
| 014 | Limits changed from five to twenty to two earliest. |
| 015 | Blue jacet normalized to jacket. Yellow hoodie correction required approval to omit the backpack. |
| 016 | Adding Camera 7 retained Camera 6. |
| 017 | Most crowded returned an activity report. The follow-up used its single leader for a fresh red jacket review. Ties require the operator to choose. |
| 018 | Without a backpack was refused. |
| 019 | The isolated site had no published map. A temporary revision in a rolled-back transaction expanded 0 to 0 and 2. The old plan required clarification. |
| 020 | Edge submitted a search, locked a result and returned. A fresh Camera 2 outfit replaced the previous description. Prior results cleared. Earliest and latest each returned three ordered observations with the real text worker. |

Unit tests include multi-slice retrieval with an irrelevant early observation, ties, photo, text and mixed inputs. These checks test ordering and scope. They do not establish clothing accuracy or full-site throughput.
