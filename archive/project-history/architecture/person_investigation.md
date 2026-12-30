# R5 person investigation and export

## Operator workflow

1. Open a completed indexed search, play a result and select **Lock person**. The reference remains tied to that original observation and model. The browser keeps the lock in the tab session.
2. Edit **Investigation scope** in the site time zone. Choose a start, an end and any site cameras, or select all. Select **Review indexed coverage** to see time available for search and exact gap intervals. A scope with zero indexed footage or unresolved overlapping sources cannot run.
3. Select **Find further sightings** to compare the reference with compatible appearance vectors in the approved snapshot. The selected interval can begin after the locked observation, and its cameras can exclude the reference camera. A widening request does not create video jobs. New footage indexed after the scope review waits for a fresh scope review.
4. Play candidate evidence and accept or reject each possible sighting. The accepted timeline includes the reference, preserves repeat visits and orders them by observed time. Clicking the active decision clears it. A reference without additional usable matches still produces a one-stop timeline.
5. Save the review and reopen it from **Saved journeys** on the original Search History item. The save includes the reference, reviewed scope, indexed coverage, candidates and decisions, pinned camera layout, topology revision and appearance model. Concurrent edits to an older review version are rejected.
6. Preview **Export journey map**. Download a PNG with the numbered map, visit timeline and coverage summary, or a PDF that also lists exact coverage gap intervals. The report marks unsaved decisions as a draft and shows the site zone and map revision. Dashed arrows show chronological links between sightings. The user verifies possible identity matches against footage.

## Retention and validation

A new scope proposal is valid for ten minutes. An evaluated yet unsaved review is available for one hour. Saving starts a 30-day review retention period. Further edits preserve its expiry. The preview enforces expiry on reads and removes expired rows during the existing site maintenance pass. Review records store links to crops and recordings. They create no extra image or video copies. A crop or recording can expire earlier under the existing cache or recorder policy. An unavailable crop is marked in the UI, and a saved review can still be read or exported as metadata before its own expiry.

The server validates that the reference belongs to the original search and that both the reference and candidates still use valid indexed feature attempts when comparing vectors. It reuses the original graph revision. After full-scope appearance comparison, the server applies the pinned camera relationships to the best 120 appearance candidates and displays up to 30 for review. Timing contributes for compatible clock revisions. Unknown routes and repeat visits remain eligible. The absence of results does not establish that a person was absent.

## Preview evidence

- The initial one-minute scope on Cameras 0 and 1 compared 99 eligible tracks and returned sightings outside the 20 text results.
- The widened scope used Cameras 1, 5 and 7 from 12:47 to 12:51 Asia/Kolkata on 25 December 2026. The Camera 0 reference preceded the window. Each selected camera had 180 indexed seconds and 60 missing seconds. The comparison considered 369 tracks and returned a Camera 7 candidate outside the original camera set. Reference and candidate JPEGs loaded. The site had 75 feature jobs before and after.
- API checks verified empty coverage rejection, idempotent evaluation, one-stop review, updates with the wrong review version, rejection of decisions outside the candidate set, expired metadata and unavailable evidence. The expiry checks altered only a disposable journey record.
- Chrome widened the scope, displayed gaps, saved accepted and rejected decisions, reopened the saved journey after reload, and downloaded valid PNG and PDF files.
- The focused Python suite passed 24 tests. The production build passed. The real-footage preview used map revision 0. The ranking test separately verified the directed timing prior and neutral handling of unknown routes. The preview demonstrates retrieval and review. Identity accuracy remains part of controlled evaluation.
