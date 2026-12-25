"""Promote reviewed, clocked V1 channels on a frozen rehearsal snapshot."""

import json
from datetime import timedelta
from hashlib import sha256

from sqlalchemy import text

from app.storage.archive import register_segments


def fingerprint(payload):
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def transfer(conn, site, origin, version, channel, mapping):
    """One atomic checkpoint per channel. Return the number of newly linked rows."""
    run, camera = channel.split("/")
    args = dict(
        site=site,
        origin=origin,
        version=version,
        run=run,
        camera=int(camera),
        revision=mapping["revision"],
        zero=mapping["source_zero_us"],
    )
    if not str(conn.scalar(text("SELECT current_database()"))).startswith("m1_"):
        raise ValueError("Only rehearsal databases support legacy promotion")
    revision = conn.execute(
        text(
            """
        SELECT r.starts_at,r.ends_at,r.fingerprint,r.clock_revision,s.payload,
               u.model_id,m.payload AS encoder
        FROM archive_recording_revisions r
        JOIN archive_revision_status a ON a.revision_id=r.id
        JOIN run_videos v ON v.run_id=:run AND v.camera=:camera
        JOIN sources s ON s.id=v.source_id
        JOIN runs u ON u.id=v.run_id
        JOIN model_versions m ON m.id=u.model_id
        WHERE r.site_id=:site AND r.id=:revision AND a.available AND a.current_revision
        AND u.status='completed' FOR UPDATE OF a
    """
        ),
        args,
    ).one()
    if (
        not revision.starts_at
        or revision.fingerprint != mapping["fingerprint"]
        or revision.clock_revision != mapping["clock_revision"]
        or fingerprint(revision.payload) != mapping["source_digest"]
        or revision.model_id != mapping["appearance"]
        or fingerprint(revision.encoder) != mapping["encoder_digest"]
        or not mapping["pipeline"]
        or mapping["media_verified"] is not True
        or not mapping["semantic"]
    ):
        raise ValueError("Unverified recording, model or clock")
    args.update(
        appearance=revision.model_id,
        semantic=mapping["semantic"],
        pipeline=fingerprint(mapping),
        duration=(revision.ends_at - revision.starts_at) // timedelta(microseconds=1),
    )
    link = conn.execute(
        text(
            """
        SELECT id,destination FROM archive_legacy_links
        WHERE site_id=:site AND origin=:origin AND run_id=:run
        AND mapping_version=:version AND kind='channel'
        AND local_key=jsonb_build_array(CAST(:camera AS integer))::text FOR UPDATE
    """
        ),
        args,
    ).one()
    if link.destination:
        if str(link.destination) != str(args["revision"]):
            raise ValueError("Conflicting revision")
        return 0
    # Reuse the reviewed hashes and reasons as the restart checkpoint.
    conn.execute(
        text(
            """
        CREATE TEMP TABLE evidence ON COMMIT DROP AS
        SELECT l.id,l.kind,l.local_key,l.destination,l.reason,l.digest
        FROM archive_legacy_links l
        JOIN tracklets t ON t.run_id=l.run_id AND t.camera=:camera
          AND t.key=(l.local_key::jsonb->> CASE WHEN l.kind='semantic' THEN 1 ELSE 0
              END)
        WHERE l.site_id=:site AND l.origin=:origin AND l.run_id=:run
          AND l.mapping_version=:version AND l.kind <> 'channel'
    """
        ),
        args,
    )
    expected = conn.scalar(text("SELECT count(*) FROM pg_temp.evidence"))
    register_segments(conn, site, args["revision"])
    linked = _copy(conn, args, expected) if expected else 0
    conn.execute(
        text(
            """
        UPDATE archive_legacy_links SET reason='mapped',destination=:revision WHERE
            id=:id
    """
        ),
        dict(id=link.id, revision=args["revision"]),
    )
    conn.execute(text("DROP TABLE pg_temp.evidence"))
    return linked + 1


def _copy(conn, args, expected):
    def execute(sql):
        return conn.execute(text(sql), args)

    # Legacy replay outputs do not attest to every decoded frame. Keep partial
    # coverage until the stage validator independently confirms completeness.
    execute(
        """
        INSERT INTO archive_feature_work(site_id,segment_id,stage,fingerprint,state)
        SELECT :site,id,'legacy',:pipeline,'partial' FROM archive_segments
        WHERE revision_id=:revision AND version='utc5-v1'
        ON CONFLICT DO NOTHING
    """
    )
    execute(
        """
        INSERT INTO archive_tracks(site_id,work_id,local_key,start_us,end_us)
        SELECT :site,w.id,t.key,t.start_us-:zero,t.end_us-:zero
        FROM tracklets t JOIN archive_segments s ON s.revision_id=:revision
        JOIN archive_feature_work w ON w.segment_id=s.id AND w.fingerprint=:pipeline
        JOIN archive_recording_revisions r ON r.id=s.revision_id
        WHERE t.run_id=:run AND t.camera=:camera AND w.stage='legacy'
          AND t.start_us-:zero >= 0 AND t.end_us-:zero < :duration
          AND s.starts_at <= r.starts_at+(t.start_us-:zero)*interval '1 microsecond'
          AND s.ends_at > r.starts_at+(t.start_us-:zero)*interval '1 microsecond'
    """
    )
    execute(
        """
        INSERT INTO archive_observations(site_id,track_id,frame,offset_us,evidence)
        SELECT :site,t.id,o.frame,o.timestamp_us-:zero,o.payload FROM observations o
        JOIN archive_tracks t ON t.local_key=o.track
        JOIN archive_feature_work w ON w.id=t.work_id
        JOIN archive_segments s ON s.id=w.segment_id
        WHERE o.run_id=:run AND w.fingerprint=:pipeline AND s.revision_id=:revision
          AND o.timestamp_us-:zero BETWEEN t.start_us AND t.end_us
    """
    )
    for name, size in (("appearance", 1280), ("semantic", 512)):
        args[name + "_id"] = execute(
            f"""
            INSERT INTO archive_model_versions(site_id,fingerprint,dimensions,
                preprocessing,metric)
            VALUES (:site,:{name},{size},:pipeline,'cosine')
            ON CONFLICT (site_id,fingerprint,dimensions,preprocessing,metric)
            DO UPDATE SET metric=excluded.metric RETURNING id
        """
        ).scalar_one()
    execute(
        """
        INSERT INTO archive_appearance_vectors(site_id,owner_id,model_id,embedding)
        SELECT :site,t.id,:appearance_id,v.embedding FROM vectors v
        JOIN archive_tracks t ON t.local_key=v.track
        JOIN archive_feature_work w ON w.id=t.work_id
        JOIN archive_segments s ON s.id=w.segment_id
        WHERE v.run_id=:run AND v.model_id=:appearance AND w.fingerprint=:pipeline
          AND s.revision_id=:revision
    """
    )
    execute(
        """
        WITH media AS (
            INSERT INTO archive_media(site_id,observation_id,locator)
            SELECT :site,o.id,'v1/' || v.run_id || '/' || v.track || '/' || v.frame
            FROM semantic_crops v JOIN archive_tracks t ON t.local_key=v.track
            JOIN archive_feature_work w ON w.id=t.work_id
            JOIN archive_segments s ON s.id=w.segment_id
            JOIN archive_observations o ON o.track_id=t.id AND o.frame=v.frame
            WHERE v.run_id=:run AND v.model=:semantic AND v.embedding IS NOT NULL
              AND w.fingerprint=:pipeline AND s.revision_id=:revision
            RETURNING id,observation_id
        )
        INSERT INTO archive_semantic_vectors(site_id,owner_id,model_id,embedding)
        SELECT :site,m.id,:semantic_id,v.embedding FROM media m
        JOIN archive_observations o ON o.id=m.observation_id
        JOIN archive_tracks t ON t.id=o.track_id
        JOIN semantic_crops v ON v.track=t.local_key AND v.frame=o.frame
        WHERE v.run_id=:run AND v.model=:semantic
    """
    )
    linked = execute(
        """
        WITH targets AS (
            SELECT t.id,t.local_key FROM archive_tracks t
            JOIN archive_feature_work w ON w.id=t.work_id
            JOIN archive_segments s ON s.id=w.segment_id
            WHERE s.revision_id=:revision AND w.fingerprint=:pipeline
        ), links AS (
            SELECT 'track' kind,jsonb_build_array(local_key)::text k,id FROM targets
            UNION ALL SELECT 'observation',jsonb_build_array(t.local_key,
                o.frame)::text,o.id
                FROM targets t JOIN archive_observations o ON o.track_id=t.id
            UNION ALL SELECT 'appearance',jsonb_build_array(t.local_key)::text,t.id
                FROM targets t JOIN archive_appearance_vectors v ON v.owner_id=t.id
            UNION ALL SELECT 'semantic',jsonb_build_array(CAST(:semantic AS text),
                t.local_key,o.frame)::text,m.id
                FROM targets t JOIN archive_observations o ON o.track_id=t.id
                JOIN archive_media m ON m.observation_id=o.id
        )
        UPDATE archive_legacy_links l SET destination=a.id,reason='mapped'
        FROM evidence e JOIN links a ON a.kind=e.kind AND a.k=e.local_key WHERE
            l.id=e.id
    """
    ).rowcount
    if linked != expected:
        raise ValueError("Incomplete output or incompatible timing/model")
    return linked
