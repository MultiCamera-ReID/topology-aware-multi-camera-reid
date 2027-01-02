# Local operator acceptance

U7 checks whether someone new to PersonReId can finish a real investigation without coaching. Record the desktop release and evidence here. Keep credentials, photos, local database dumps and exports out of Git.

## Trial setup

Use a disposable installation. Leave existing sites alone. Give the participant a private installation code, the browser address, the recording path and the task below. The observer should avoid hints about controls. Record every intervention, including help with sign-in. If indexing finishes too quickly, record the timing and repeat that part on a longer fixture.

> Your eight cameras share a recording folder named `/archive`. Each recording starts at midnight on 30 December 2026 in Asia/Kolkata and lasts six seconds. Set up a site and connect the recordings. Find someone in a white shirt while recordings are still being prepared. Show which cameras and times you searched. Choose a sighting to investigate, compare possible matches, correct a mistaken selection, save your decisions, reopen the investigation and print it to PDF. Explain any missing coverage or map.

Run the date correction exercise separately. Start with identical midnight times, then find a valid five-minute interval. Check whether the participant notices the difference between requested and available footage. Have them try no coverage, partial coverage, one camera and all cameras. When a published map exists, compare its printed route with the saved review.

## Original assisted trial

Record elapsed time per task, what happened, help given and the first point of confusion. Capture outcomes even when a task fails. A model returning no matching person does not by itself establish a UI failure.

| Task | Independent outcome | Time and help |
|---|---|---|
| First sign-in, site and recording connection | Assisted. Two future-date imports failed, then eight recordings connected after date guidance. | About 3.5 seconds per failed import. Total time unknown. |
| Progress and search during active indexing | Pending | |
| Date correction and camera coverage | Pending | |
| Lock, compare, undo, save and reopen | Pending | |
| Print to PDF and explain the maps | Pending | |

## Independent retest on accept-fixed

Use the [U7f build and regression record](../architecture/OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md#u7f-retest-record). Record only what the participant did. Keep the setup code, account details and evidence files private. Give the participant the task above before showing any of the observer checks below.

| Observer check | Outcome | Elapsed time, first confusion, errors and help |
| --- | --- | --- |
| First sign-in, site and shared recording start | Pending | |
| Search while indexing and explain the available footage | Pending | |
| Lock, compare, correct a decision, save and reopen | Pending | |
| Print through Edge to PDF and explain the route and missing map | Pending | |
| Correct the equal endpoints, compare partial and empty coverage, one camera and all cameras | Pending | |
| Check real Edge zoom at 125%, 150% and 200% for clipped or unreachable controls | Pending | |
| Inspect a native print with a published map for readable labels, route, exclusions and revision | Pending | |

Independent installation, backup, restore and rollback on a second machine remain a separate [I3 requirement](local_recovery.md). Full-size connection timing remains in [U3](connection_readiness.md). Local trials cannot substitute for [D3](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md).

## U7a follow-up, 1 January 2027

The operator preview on 5227 received the frontend from u7a-review, manifest SHA-256 2fcf6e01540c5eebded401d6383622216e6d5acd500721c97fcb4e857878a56b. The API and worker stayed on the previous package. The [U7a browser checks](../architecture/OPERATOR_ACCEPTANCE_REMEDIATION_PLAN.md) used a separate engineering site. Clicking the tile accepts a sighting. Use Footage to inspect a pending candidate without accepting it. A fresh uncoached workflow and native print verification remain open.

## U7b follow-up, 1 January 2027

The frontend and API on 5227 were updated from u7b-release, manifest SHA-256 3b0bb007e556f2f37910f3edd74a38905d78e5b1ee46c447f23ac23c2789a54f. Eight registered recordings and 24 completed indexing jobs remained. Edge on the separate site showed that P41 was enabled on its own and immediately after P40. The earlier disabled state remains unexplained. P31 returned no proposed cameras. The next valid turn used all eight, then an explicit exclusion left seven. These were planning checks. Keep human sign-off open.

## Engineering checks, 1 January 2027

The Windows CPU candidate used application baseline `fd449f3` plus the U7 startup changes. Its package manifest SHA-256 was `0db6768a7f46d4dc5141f6915039eaa30e151053a339a71428c2eb5ef909775b`. The operator site and eight-camera engineering preview use separate databases, accounts, recordings and ports. Docker's default network pool was crowded, so the two new disposable projects used explicit local subnets.

- The first text request used to pay the full model load cost within a 50-second timeout. Local startup now runs a warmup query. A recent warmup heartbeat allows a bounded retry of the same results request. It never submits a second search or starts additional indexing. Worker loss and ordinary failures still require explicit retry.
- The new site reported text readiness in 9.6 seconds and the existing site in 11.7 seconds from worker warmup start. These exclude container startup. A fresh five-minute, eight-camera text query returned 20 sightings in 4.25 seconds after readiness.
- Edge checked automatic continuation at 1366 and 390 pixels using simulated startup responses. The phone-width test stopped the wait, checked that polling ceased, and retried. An unrelated HTTP 503 stopped after one request at both widths.
- The production build passed. Python unit tests passed 460 with five optional dependency skips. Seven Node tests passed. These checks do not establish first-time usability.
