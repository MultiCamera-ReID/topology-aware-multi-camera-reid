-- psql -v site=UUID -v start=ISO8601 -v stop=ISO8601 -f r7c_capacity.sql
-- One fixed batch per interval. Refuse ambiguity from repeated registrations
-- by checking schedules_per_camera in the output.
WITH schedules AS (
    SELECT s.*, count(*) OVER (PARTITION BY camera_id) AS schedules_per_camera
    FROM archive_index_schedules s
    WHERE site_id = :'site'::uuid AND start_after = :'start'::timestamptz
      AND end_before = :'stop'::timestamptz
), jobs AS (
    SELECT DISTINCT s.id AS schedule, s.camera_id, s.created_at, w.id, w.stage,
           w.state, w.segment_id, w.output_count, w.attempt,
           w.queued_at >= s.created_at AS fresh,
           extract(epoch FROM g.ends_at - g.starts_at) AS seconds
    FROM schedules s
    JOIN archive_processing_requests q ON q.schedule_id = s.id
    JOIN archive_request_work l ON l.request_id = q.id
    JOIN archive_feature_work w ON w.id = l.work_id
    JOIN archive_segments g ON g.id = w.segment_id
), timings AS (
    SELECT j.schedule, j.stage, count(*) AS attempts,
           sum(extract(epoch FROM a.finished_at - a.started)) AS busy_s,
           max(a.finished_at) AS finished
    FROM jobs j JOIN archive_attempts a ON a.work_id = j.id
    WHERE a.started >= j.created_at
    GROUP BY j.schedule, j.stage
), tracks AS (
    SELECT t.*, j.schedule FROM jobs j JOIN archive_tracks t ON t.work_id = j.id
), media AS (
    SELECT m.*, t.schedule FROM tracks t
    JOIN archive_observations o ON o.track_id = t.id
    JOIN archive_media m ON m.observation_id = o.id
), vectors AS (
    SELECT t.schedule, 'appearance' AS kind, pg_column_size(v.embedding) AS bytes
    FROM tracks t JOIN archive_appearance_vectors v ON v.owner_id = t.id
    UNION ALL
    SELECT m.schedule, 'semantic', pg_column_size(v.embedding)
    FROM media m JOIN archive_semantic_vectors v ON v.owner_id = m.id
)
SELECT c.name, s.id, s.state, s.schedules_per_camera,
       count(j.id) AS jobs, count(*) FILTER (WHERE j.fresh) AS new_jobs,
       count(*) FILTER (WHERE j.state = 'complete') AS done,
       count(*) FILTER (WHERE j.state IN ('blocked','failed')) AS failures,
       sum(j.seconds) FILTER (WHERE j.stage='tracking' AND j.fresh) AS fresh_camera_s,
       (SELECT round(sum(busy_s),2) FROM timings WHERE schedule=s.id) AS busy_s,
       (SELECT max(finished) FROM timings WHERE schedule=s.id) AS last_finish,
       (SELECT sum(file_bytes) FROM media WHERE schedule=s.id) AS jpeg_bytes,
       (SELECT sum(bytes) FROM vectors WHERE schedule=s.id) AS embedding_bytes,
       (SELECT count(*) FROM vectors WHERE schedule=s.id AND kind='appearance') AS appearance,
       (SELECT count(*) FROM vectors WHERE schedule=s.id AND kind='semantic') AS semantic,
       md5(string_agg(j.id::text || '/' || j.attempt::text, ',' ORDER BY j.id)) AS work_signature
FROM schedules s JOIN archive_cameras c ON c.id=s.camera_id
LEFT JOIN jobs j ON j.schedule=s.id
GROUP BY c.name,s.id,s.state,s.schedules_per_camera
ORDER BY c.name;
