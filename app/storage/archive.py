"""M1 archive operations. The caller owns each SQLAlchemy transaction."""

from datetime import UTC, timedelta

from sqlalchemy import text


def activate_revision(conn, site, revision):
    """Serialize replacements per recording, including corrections to the clock."""
    recording = conn.execute(
        text(
            """
        SELECT r.id FROM archive_recordings r
        JOIN archive_recording_revisions v ON v.recording_id=r.id
        WHERE r.site_id=:site AND v.id=:revision FOR UPDATE OF r
    """
        ),
        dict(site=site, revision=revision),
    ).scalar_one()
    conn.execute(
        text(
            """
        UPDATE archive_revision_status SET current_revision=false
        WHERE current_revision AND revision_id IN
          (SELECT id FROM archive_recording_revisions WHERE recording_id=:recording)
    """
        ),
        dict(recording=recording),
    )
    conn.execute(
        text(
            """
        INSERT INTO archive_revision_status(site_id,revision_id,available,
            current_revision)
        VALUES (:site,:revision,true,true) ON CONFLICT (revision_id)
        DO UPDATE SET current_revision=true,available=true
    """
        ),
        dict(site=site, revision=revision),
    )


def buckets(start, end):
    """Clip UTC buckets to the supplied confirmed recording interval."""
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Expected an absolute, positive interval")
    cursor = start.astimezone(UTC)
    end = end.astimezone(UTC)
    while cursor < end:
        boundary = cursor.replace(second=0, microsecond=0)
        boundary += timedelta(minutes=5 - cursor.minute % 5)
        yield cursor, min(boundary, end)
        cursor = boundary


def register_segments(conn, site, revision, version="utc5-v1"):
    row = conn.execute(
        text(
            """
        SELECT starts_at, ends_at, active @> tstzrange(starts_at,ends_at) AS valid
        FROM archive_recording_revisions r
        JOIN archive_channel_bindings b ON b.id=r.binding_id
        WHERE r.site_id=:site AND r.id=:revision FOR UPDATE OF r
    """
        ),
        dict(site=site, revision=revision),
    ).one()
    if row.starts_at is None or not row.valid:
        raise ValueError("Missing clock or recording outside channel assignment")
    for start, end in buckets(row.starts_at, row.ends_at):
        delta = start - row.starts_at
        offset = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
        conn.execute(
            text(
                """
            WITH added AS (
                INSERT INTO archive_segments(site_id,revision_id,starts_at,ends_at,
                    version)
                VALUES (:site,:revision,:start,:end,:version)
                ON CONFLICT DO NOTHING RETURNING id
            )
            INSERT INTO archive_segment_inputs(site_id,segment_id,revision_id,offset_us)
            SELECT :site,id,:revision,:offset FROM added
        """
            ),
            dict(
                site=site,
                revision=revision,
                start=start,
                end=end,
                version=version,
                offset=offset,
            ),
        )


def gaps(conn, site, revision, stage, fingerprint, start, end, version="utc5-v1"):
    """Subtract compatible complete coverage for a selected source revision."""
    if start.utcoffset() is None or end.utcoffset() is None or start >= end:
        raise ValueError("Expected an absolute, positive interval")
    return conn.execute(
        text(
            """
        WITH covered AS (
            SELECT range_agg(tstzrange(s.starts_at,s.ends_at)) AS ranges
            FROM archive_segments s
            JOIN archive_revision_status r ON r.revision_id=s.revision_id
            JOIN archive_feature_work w ON w.segment_id=s.id
            WHERE s.site_id=:site AND s.revision_id=:revision AND r.current_revision
              AND s.version=:version AND w.stage=:stage AND w.fingerprint=:fingerprint
              AND w.state='complete' AND s.starts_at < :end AND s.ends_at > :start
        )
        SELECT lower(part),upper(part) FROM covered,
        LATERAL unnest(tstzmultirange(tstzrange(:start,:end)) -
                       coalesce(ranges,'{}'::tstzmultirange)) part ORDER BY lower(part)
    """
        ),
        dict(
            site=site,
            revision=revision,
            stage=stage,
            fingerprint=fingerprint,
            start=start,
            end=end,
            version=version,
        ),
    ).all()


def claim(conn, site, segment, stage, fingerprint):
    """Return a fenced lease or None when another attempt owns the work."""
    return conn.execute(
        text(
            """
        WITH claimed AS (
            INSERT INTO archive_feature_work AS w
                (site_id,segment_id,stage,fingerprint,state,attempt,expires)
            SELECT :site,:segment,:stage,:fingerprint,'leased',1,
                   clock_timestamp()+interval '5 minutes'
            FROM archive_segments s
            JOIN archive_revision_status r ON s.revision_id=r.revision_id
            WHERE s.site_id=:site AND s.id=:segment AND r.available AND
                r.current_revision
            ON CONFLICT (segment_id,stage,fingerprint) DO UPDATE
            SET state='leased',attempt=w.attempt+1,
                expires=clock_timestamp()+interval '5 minutes'
            WHERE w.state IN ('failed','partial','pending','evicted') OR w.expires <
                clock_timestamp()
            RETURNING site_id,id,attempt
        )
        INSERT INTO archive_attempts(site_id,work_id,number)
        SELECT site_id,id,attempt FROM claimed RETURNING work_id,number
    """
        ),
        dict(site=site, segment=segment, stage=stage, fingerprint=fingerprint),
    ).one_or_none()


def complete(conn, site, work, attempt, publish):
    """Publish validated outputs in the same transaction as completion."""
    args = dict(site=site, work=work, attempt=attempt)
    with conn.begin_nested():
        if not conn.scalar(
            text(
                """
            SELECT true FROM archive_feature_work WHERE site_id=:site AND id=:work
            AND state='leased' AND attempt=:attempt AND expires>clock_timestamp() FOR
                UPDATE
        """
            ),
            args,
        ):
            raise ValueError("Expired or superseded lease")
        count = publish(conn)
        if type(count) is not int or count < 0:
            raise ValueError("Expected validated output count")
        updated = conn.execute(
            text(
                """
            UPDATE archive_feature_work SET state='complete',expires=NULL,
                output_count=:count
            WHERE site_id=:site AND id=:work AND attempt=:attempt AND
                expires>clock_timestamp()
        """
            ),
            dict(args, count=count),
        )
        if updated.rowcount != 1:
            raise ValueError("Lease expired during publication")
