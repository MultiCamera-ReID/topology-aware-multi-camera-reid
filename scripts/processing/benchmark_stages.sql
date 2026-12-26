-- Run with psql -v request=<UUID> -f benchmark_stages.sql after a search.
-- Count reused work separately so older processing time is never charged again.
WITH jobs AS (
    SELECT w.id, w.stage, w.output_count, w.state,
           w.queued_at, r.created_at,
           min(a.started) AS first_start,
           max(a.finished_at) AS last_finish,
           sum(a.finished_at - a.started) AS busy
    FROM archive_processing_requests r
    JOIN archive_request_work link ON link.request_id = r.id
    JOIN archive_feature_work w ON w.id = link.work_id
    LEFT JOIN archive_attempts a ON a.work_id = w.id
    WHERE r.id = :'request'::uuid
    GROUP BY w.id, r.created_at
)
SELECT stage, count(*) AS jobs,
       count(*) FILTER (WHERE state = 'complete') AS completed,
       count(*) FILTER (WHERE last_finish <= created_at) AS reused,
       sum(output_count) AS outputs,
       round(extract(epoch FROM sum(busy) FILTER (WHERE first_start >= created_at)), 3)
           AS attempt_seconds,
       round(extract(epoch FROM min(first_start - queued_at)
           FILTER (WHERE first_start >= created_at)), 3) AS earliest_start_delay_s
FROM jobs
GROUP BY stage
ORDER BY stage;
