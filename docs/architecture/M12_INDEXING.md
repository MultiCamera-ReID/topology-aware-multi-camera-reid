# M12 optional background indexing

Open Camera registry, choose a site and expand **Add a camera schedule**.
Choose a mapped camera, a mode and a start time in the browser's time zone.
An earlier start includes historical recordings. Leave the end blank for an
ongoing schedule. A fixed end processes the catalogue available through that
time and closes when its jobs finish. Remove the schedule to return to
on-demand operation or change its settings. Compatible results stay cached.

The input is the M3 catalogue. Register finalized videos using discovery
and import. A mounted share uses the same local-folder adapter. Copying a
file to a directory alone does not establish its camera or recording time.
The recording must have ended and be current, available and readable.

## Scheduling

- With no schedules, searches alone initiate feature work.
- Continuous processing queues available segments in chronological order.
- Hybrid processing waits for interactive feature work to clear before
  scheduling another segment. Both modes put user searches first at claim
  time, including a search joining a pending background job. A running
  lease can finish before a newly submitted search begins.
- The API polls every ten seconds and locks at most 16 schedules per pass.
  Each has at most one outstanding segment. The normal V2 worker must run.
  Both encoding stages depend directly on tracking. The same feature keys
  and queue subscriptions are used for foreground and background work.
- Pausing detaches scheduled subscriptions only. Resume reattaches them.
  Remove cancels pending subscriptions. Completed feature data remains.
  The database stores the schedule and its requests across restarts.
- The displayed cursor advances after all subscribed jobs complete.
  Segment identity lets ongoing schedules pick up late imports and new
  recording revisions behind that cursor. A completed fixed range needs
  a new schedule to include subsequent imports.
- Backlog counts outstanding registered segments, including current work.
  Compare the oldest pending timestamp with the recorder's retention
  window. The recorder's actual deletion deadline is unknown. A zero
  backlog does not imply complete camera coverage. Check coverage in Search.
- Correct source conflicts or worker errors before resuming a failed
  schedule. Cache eviction and disk budgets belong to M13.

## API and deployment

Alembic revision `0013_background_indexing` adds schedule records and
request ownership. No schedule is enabled by migration. Under
`/v2/sites/{site}/indexing-schedules`, GET lists progress and POST accepts
`camera_id`, `start_after`, optional `end_before` and `mode`. Use ISO times
with offsets. POST to `/{id}/pause`, `/{id}/resume` or `/{id}/stop` to
control a schedule. POST to `/tick` runs one site pass. The browser uses
the POST controls through the V2 proxy.

## Local acceptance evidence

An isolated PostgreSQL database and API on port 8012 used three six-second
960 × 540 clips derived from SCOUT sequence 2 camera 5 at 10 fps. Times
were assigned for the exercise. No original recording was changed.

1. A cold continuous schedule created three jobs. A claim while paused
   returned no work. Resume restored the subscription.
2. A second, interactive segment was submitted later. The CPU worker
   completed its tracking, appearance and semantic jobs before claiming
   the earlier background work. The first background clip had zero tracks
   and completed all three stages.
3. An ongoing hybrid schedule reused those six jobs and processed a third
   clip with six tracks, six appearance vectors and eight semantic vectors.
   A new prompt reused nine jobs with zero newly queued jobs.
4. The paused state survived an API restart. A fourth clip registered
   behind the cursor remained pending while paused. After resume the
   background poller reached 12 of 12 complete with zero outstanding.
5. Through the preview web proxy, a separate cached schedule completed
   three jobs, a repeated tick queued zero windows, and removal restored
   on-demand mode. The preview retained its 24 completed feature jobs.

This establishes scheduling behavior on local clips. It does not establish
sustained throughput for a live campus or integration with a proprietary NVR.
