-- Run in psql with -v site=<uuid>. Only temporary relations are written.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout = '180s';
CREATE TEMP TABLE seed_vectors ON COMMIT DROP AS
SELECT o.track_id, sv.embedding, sv.model_id
FROM archive_semantic_vectors sv
JOIN archive_media m ON m.site_id=sv.site_id AND m.id=sv.owner_id
JOIN archive_observations o ON o.site_id=m.site_id AND o.id=m.observation_id
WHERE sv.site_id=:'site'::uuid;

CREATE TEMP TABLE candidates (
    replica integer, track_id uuid, embedding vector(512)
) ON COMMIT DROP;
CREATE TEMP TABLE timings (
    copies integer, candidates bigint, relation_bytes bigint, elapsed_ms numeric
) ON COMMIT DROP;

DO $$
DECLARE
    query_vector vector(512);
    multiplier integer;
    previous integer := 0;
    started timestamptz;
    matches integer;
    n bigint;
    bytes bigint;
BEGIN
    IF (SELECT count(DISTINCT model_id) FROM seed_vectors) <> 1
        OR (SELECT count(*) FROM seed_vectors) > 1000 THEN
        RAISE EXCEPTION 'Expected one semantic model and 1 to 1000 demo vectors';
    END IF;
    SELECT embedding INTO query_vector FROM seed_vectors ORDER BY track_id, embedding LIMIT 1;
    FOREACH multiplier IN ARRAY ARRAY[1, 10, 100] LOOP
        INSERT INTO candidates
        SELECT i, track_id, embedding FROM seed_vectors
        CROSS JOIN generate_series(previous + 1, multiplier) i;
        previous := multiplier;
        ANALYZE candidates;
        SELECT count(*) INTO n FROM candidates;
        bytes := pg_total_relation_size('pg_temp.candidates');
        FOR trial IN 0..20 LOOP
            started := clock_timestamp();
            SELECT count(*) INTO matches FROM (
                SELECT * FROM (
                    SELECT DISTINCT ON (replica, track_id) replica, track_id,
                           embedding <=> query_vector AS distance
                    FROM candidates
                    ORDER BY replica, track_id, distance
                ) ranked ORDER BY distance LIMIT 20
            ) top_tracks;
            IF matches <> 20 THEN
                RAISE EXCEPTION 'Expected at least 20 tracks';
            END IF;
            IF trial > 0 THEN
                INSERT INTO timings VALUES
                    (multiplier, n, bytes, extract(epoch FROM clock_timestamp()-started)*1000);
            END IF;
        END LOOP;
    END LOOP;
END $$;

SELECT copies, candidates, relation_bytes,
       round(percentile_disc(0.50) WITHIN GROUP (ORDER BY elapsed_ms), 2) AS median_ms,
       round(percentile_disc(0.95) WITHIN GROUP (ORDER BY elapsed_ms), 2) AS p95_ms
FROM timings GROUP BY copies, candidates, relation_bytes ORDER BY copies;
ROLLBACK;
