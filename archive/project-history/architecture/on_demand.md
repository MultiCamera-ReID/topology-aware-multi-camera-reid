# M5 on-demand segment scheduling

M5 is the scheduling layer for V2's no-upload workflow. The user selects
registered cameras and a time window; the backend checks the existing archive
catalogue and current files, then plans work only for covered segments in that
scope. It does not copy or upload recordings, and it does not pre-index the
rest of the archive.

## Plan and submit

Create a short-lived plan with POST /v2/sites/{site}/work-plans:

    {
      "camera_ids": ["..."],
      "starts_at": "2026-01-02T10:00:00+05:30",
      "ends_at": "2026-01-02T11:00:00+05:30",
      "features": {
        "tracking": "tracker-build-id",
        "appearance": "appearance-model-build-id"
      }
    }

The server returns each camera's covered and missing seconds, missing time
intervals, unavailable source files, source-overlap conflicts, relevant segment
count, and the amount of work already cached, already queued or needing a queue
entry. The plan lasts ten minutes. Timestamps must include an offset. The
initial API accepts at most 256 cameras, 31 days and 20,000 five-minute
segments. Larger requests return a clear scope limit so a prompt planner can
narrow or partition them rather than silently create an unbounded backlog.

Submit the confirmed plan with
POST /v2/sites/{site}/work-plans/{plan}/submit and an Idempotency-Key header.
Submission attaches the request to unique (segment, stage, fingerprint) work.
Appearance and semantic work require a tracking fingerprint and depend on
tracking for the same segment. An existing compatible completed item is
reused. An existing active item is shared by the new request. A file that is
missing under its configured local-folder root is reported as missing and is
not queued. Overlapping current recordings for the same camera are surfaced as
an ambiguity and block submission so duplicate camera evidence is not silently
counted twice.

GET /v2/sites/{site}/work-requests/{request} reports current stage counts and
coverage. Pause, resume and cancel operate on that request's subscription.
Pausing or cancelling one request does not cancel work needed by another
request. Work with no active subscribers is not newly claimed; a leased worker
is asked to stop when it renews at a checkpoint.

## Worker contract

POST /v2/processing/claim leases the oldest ready job using PostgreSQL
SKIP LOCKED, respecting stage dependencies and active subscribers. The
response includes the site, camera, recording-relative path, local root and
channel mapping needed by a trusted local worker. Secret-like source settings
are not returned. Lease lifetime is bounded to 30 minutes.

The worker renews, completes or fails with its work ID, worker ID and attempt
number. Completion is fenced by the current unexpired attempt. Failure and
expired leases can be reclaimed as a later attempt. A stale worker receives
409 and cannot publish over the newer attempt. Completed empty work is
represented by output_count: 0, distinct from failure.

Failed jobs are retried up to three attempts. After the third failure,
dependent stages are marked blocked so the request reports partial or failed
completion instead of remaining queued forever. A source that changes after
planning is blocked immediately, along with its dependent stages.

This milestone supplies scheduling, subscription sharing, lease/retry
semantics and worker endpoints. It does not claim that tracking or vector
encoders have been connected to these workers yet; stage-specific processing
and search-result presentation follow in later milestones. The worker
endpoints are currently a trusted local-service boundary and need deployment
authentication in M16.

## Storage and verification

Migration 0010_on_demand_work adds expiring plans, idempotent processing
requests, request-to-work subscriptions, feature dependencies, queue ordering
and attempt outcomes. Existing M1 segment and feature rows remain in place.
The planner only stats registered local files; it does not open or hash them
again. It relies on current recording revision and availability state from the
catalogue.

Unit coverage checks scope bounds and exact time-gap arithmetic. Disposable
database tests create a registered recording, plan two five-minute segments,
share work across two requests, pause one subscriber, run dependency-ordered
worker attempts, report a footage gap, retry a failed attempt and reject a
stale completion. M2-M4 integration tests are also run on the migrated test
database. No user archive is modified.
