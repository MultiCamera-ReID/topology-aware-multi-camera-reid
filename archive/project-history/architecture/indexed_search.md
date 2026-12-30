# R3c indexed archive search

Planning selects current, readable recording segments with completed tracking, appearance and semantic work for the current pipeline. The encoder work must depend on the selected tracking job. A completed empty segment counts toward indexed coverage. Registered seconds and indexed seconds are shown separately. The gap list distinguishes intervals without a readable recording from unindexed, pending, failed and expired feature work.

Each proposal expires after ten minutes. It records the approved job IDs and attempt versions. Submission rechecks the pipeline, current footage and job state, then attaches completed jobs to History in one bulk insert. A partial proposal offers **Search available indexed footage**. A proposal without indexed footage cannot be submitted. Each follow-up or scope edit makes a new proposal. A completed proposal continues to use its approved snapshot if additional footage is indexed later. A stale snapshot returns a review error.

Search does not attach a processing subscription or enqueue feature jobs. Query encoding still needs a running text worker. Result and evidence reads coalesce cache access timestamps within five minutes. Cache cleanup and request creation serialize at the site during snapshot attachment. The existing expiration policy governs evidence availability. R6 covers stronger retention guarantees and broad archive retrieval performance.

The legacy explicit work API remains for existing scripted processing workflows. The Search UI and prompt endpoints use indexed search exclusively, and the legacy submission endpoint rejects prompt plans. Historical requests can still be opened. An older paused person search requires a fresh indexed proposal to run again.

## Local verification

The API checks ran against the eight-camera Sequence 1 preview. All scopes used 25 December 2026 between 12:56 and 12:57 Asia/Kolkata.

| Scope | Verified result |
|---|---|
| Camera 7 | 60 indexed seconds, three cached feature jobs, 20 returned matches and a valid JPEG response. |
| Cameras 7 and 0 | 60 indexed seconds on Camera 7 and an unindexed gap on Camera 0. Results came from Camera 7. |
| Camera 0 | No indexed footage in the scope. Both prompt submission and the legacy prompt-plan submission path returned HTTP 409. |
| Follow-up and retry | Follow-ups produced new indexed proposals. The same idempotency key returned the same request. |
| Expired or changed review | The API rejected an expired plan with HTTP 410 and a changed attempt snapshot with HTTP 409. |

The site had 75 feature jobs before and after the API checks. The snapshot regression test also checked that newly completed work stays outside the approved snapshot and that an unrelated tracking prerequisite cannot qualify a segment. The changed-attempt test altered only a disposable proposal. Live recorder replacement and eviction race testing remain part of the deployment and storage qualification.

Chrome in America/New_York submitted the partial scope with site time Asia/Kolkata, loaded a result JPEG, reopened the request from its saved URL and disabled the search button for an empty index interval. The browser displays result timestamps in the site zone. The focused Python suite passed 20 tests, and the web production build passed.
