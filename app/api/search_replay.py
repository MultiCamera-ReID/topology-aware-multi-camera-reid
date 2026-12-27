"""Persist only the ordered, reviewed result references. Scope lives on the plan."""

import json
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from app.core.archive_media import media_path


def references(rows):
    return [
        {
            "track": str(row["track_id"]),
            "media": str(row["media_id"]),
            "observation": str(row["observation_id"]),
            "score": row["similarity"],
            "ranks": row.get("ranks"),
        }
        for row in rows
    ]


def save_references(db, site, request, rows):
    # The first successful retrieval wins, even if two browser tabs reopen it.
    saved = db.scalar(
        text("""
            UPDATE archive_processing_requests
            SET result_refs=CAST(:refs AS jsonb),
                review_expires_at=now()+coalesce((
                    SELECT crop_retention FROM archive_cache_policies
                    WHERE site_id=:site
                ), interval '30 days')
            WHERE site_id=:site AND id=:request AND review_expires_at IS NULL
            RETURNING id
        """),
        {"site": site, "request": request, "refs": json.dumps(references(rows))},
    )
    db.commit()
    if not saved:
        raise HTTPException(409, "Review already saved. Reopen it from History.")


def restore_rows(db, site, request, refs):
    if not refs:
        return []
    # get_request has already rechecked the feature attempts and source revisions.
    records = db.execute(
        text("""
            SELECT t.id AS track_id,t.local_key,o.id AS observation_id,
                m.id AS media_id,m.locator,cam.name AS camera,
                r.id AS revision_id,r.starts_at AS recording_start,
                r.ends_at AS recording_end,cam.id::text AS camera_id,r.clock_revision,
                s.starts_at+t.start_us*interval '1 microsecond' AS track_start,
                s.starts_at+t.end_us*interval '1 microsecond' AS track_end,
                s.starts_at+o.offset_us*interval '1 microsecond' AS observed_at,
                o.evidence
            FROM archive_processing_requests q
            JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
            JOIN archive_request_work rw ON rw.site_id=q.site_id AND rw.request_id=q.id
            JOIN archive_feature_work w ON w.site_id=q.site_id AND w.id=rw.work_id
                AND w.stage='tracking' AND w.state='complete'
                AND (p.scope->'indexed_work'->>w.id::text)::int=w.attempt
            JOIN archive_segments s ON s.site_id=w.site_id AND s.id=w.segment_id
            JOIN archive_recording_revisions r ON r.site_id=s.site_id
                AND r.id=s.revision_id
            JOIN archive_revision_status rs ON rs.site_id=r.site_id
                AND rs.revision_id=r.id
                AND rs.available AND rs.current_revision
            JOIN archive_channel_bindings b ON b.site_id=r.site_id AND b.id=r.binding_id
            JOIN archive_cameras cam ON cam.site_id=b.site_id AND cam.id=b.camera_id
            JOIN archive_tracks t ON t.site_id=w.site_id AND t.work_id=w.id
            JOIN archive_observations o ON o.site_id=t.site_id AND o.track_id=t.id
            JOIN archive_media m ON m.site_id=o.site_id AND m.observation_id=o.id
            WHERE q.site_id=:site AND q.id=:request AND m.id=ANY(:ids)
              AND p.scope->'camera_ids' ? cam.id::text
              AND s.starts_at+o.offset_us*interval '1 microsecond'
                  >= (p.scope->>'starts_at')::timestamptz
              AND s.starts_at+o.offset_us*interval '1 microsecond'
                  < (p.scope->>'ends_at')::timestamptz
        """),
        {"site": site, "request": request, "ids": [UUID(i["media"]) for i in refs]},
    ).mappings()
    by_id = {str(row["media_id"]): row for row in records}
    rows = []
    for item in refs:
        row = by_id.get(item["media"])
        try:
            valid = (
                row is not None
                and str(row["track_id"]) == item["track"]
                and str(row["observation_id"]) == item["observation"]
                and media_path(row["locator"], site).is_file()
            )
        except (ValueError, OSError):
            valid = False
        if not valid:
            raise HTTPException(
                410, "Saved evidence is unavailable. Review a new search."
            )
        rows.append(dict(row, similarity=item["score"], ranks=item["ranks"]))
    return rows
