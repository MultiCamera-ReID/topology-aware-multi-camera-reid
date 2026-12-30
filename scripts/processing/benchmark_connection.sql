-- Run with psql -v job=<import UUID> on a fresh site, one import, one model
-- version, no resets/rescans. checked_at is mutable after a subsequent scan.
-- This measures processing latency, not current authorization or coverage.
BEGIN TRANSACTION READ ONLY;

SELECT item.ordinality AS video, item.file->>'channel' AS camera,
       f.file_bytes, f.checked_at,
       f.checked_at - lag(f.checked_at, 1, j.created_at)
           OVER (ORDER BY item.ordinality) AS registration_time
FROM archive_import_jobs j
CROSS JOIN LATERAL jsonb_array_elements(j.items) WITH ORDINALITY AS item(file, ordinality)
LEFT JOIN archive_source_files f ON f.site_id=j.site_id AND f.source_id=j.source_id
    AND f.external_key=item.file->>'relative_path'
WHERE j.id=:'job'::uuid ORDER BY item.ordinality;

WITH batch AS (
    SELECT * FROM archive_import_jobs WHERE id=:'job'::uuid
), segments AS (
    SELECT DISTINCT s.id,s.site_id FROM batch j
    JOIN archive_source_files f ON f.site_id=j.site_id AND f.source_id=j.source_id
    JOIN archive_segments s ON s.site_id=f.site_id AND s.revision_id=f.revision_id
    WHERE s.version='utc5-v1' AND EXISTS (
        SELECT FROM jsonb_array_elements(j.items) file
        WHERE file->>'relative_path'=f.external_key
    )
), timings AS (
    SELECT s.id,min(a.started) AS first_pickup,
           max(a.started-w.queued_at) AS longest_queue,
           CASE WHEN count(DISTINCT w.stage) FILTER
               (WHERE w.state='complete' AND a.finished_at IS NOT NULL)=3
               THEN max(a.finished_at) END AS ready_at
    FROM segments s LEFT JOIN archive_feature_work w
      ON w.site_id=s.site_id AND w.segment_id=s.id
      AND w.stage IN ('tracking','appearance','semantic')
    LEFT JOIN archive_attempts a ON a.site_id=w.site_id AND a.work_id=w.id
      AND a.number=w.attempt
    GROUP BY s.id
)
SELECT j.done, j.item_count, j.failures,
       CASE WHEN j.done=j.item_count THEN j.updated_at-j.created_at END AS registration,
       min(t.first_pickup)-j.created_at AS first_pickup,
       max(t.longest_queue) AS longest_queue_to_pickup,
       count(t.ready_at) AS prepared, count(t.id) AS segments,
       min(t.ready_at)-j.created_at AS first_prepared,
       CASE WHEN j.done=j.item_count AND j.failures='{}'::jsonb
                 AND count(t.ready_at)=count(t.id)
            THEN max(t.ready_at)-j.created_at END AS full_index
FROM batch j LEFT JOIN timings t ON true
GROUP BY j.done,j.item_count,j.failures,j.created_at,j.updated_at;
COMMIT;
