"""Bounded work planning and dependency-aware claims for on-demand archive work."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from app.storage.discovery import (
    candidate_under_root,
    check_channel_path,
    configured_root,
)

FEATURES = {"tracking", "appearance", "semantic"}
MAX_SEGMENTS = 20_000
PLAN_TTL = timedelta(minutes=10)

_file_checks = ThreadPoolExecutor(max_workers=8, thread_name_prefix="archive-stat")


def _recording_issue(row, root):
    if row["adapter"] != "local-folder":
        return "source adapter does not provide local bounded reads"
    unavailable = "recording file is unavailable under its configured root"
    if root is None:
        return unavailable
    try:
        path = candidate_under_root(root, row["external_key"])
        check_channel_path(root, path, row["channel"], row["settings"])
        signature = path.stat()
        if (
            row["file_bytes"] is None
            or row["file_revision_id"] != row["revision_id"]
            or row["fingerprint"] != row["content_fingerprint"]
            or row["file_bytes"] != signature.st_size
            or row["modified_ns"] != signature.st_mtime_ns
        ):
            return unavailable
    except (KeyError, OSError, ValueError, RuntimeError):
        return unavailable
    return None


def _recording_checks(rows):
    """Reuse roots only during one inspection. Keep DB operations on the caller."""
    roots = {}
    allowed = os.getenv("ARCHIVE_ROOT", "/archive")
    for start in range(0, len(rows), 32):
        batch = rows[start : start + 32]
        checks = []
        for row in batch:
            root = None
            if row["adapter"] == "local-folder":
                value = row["settings"].get("root")
                if isinstance(value, str) and value:
                    if value not in roots:
                        try:
                            roots[value] = configured_root(value, allowed)
                        except (OSError, ValueError, RuntimeError):
                            roots[value] = None
                    root = roots[value]
            checks.append(_file_checks.submit(_recording_issue, row, root))
        for row, check in zip(batch, checks, strict=True):
            yield row, check.result()


def _merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if not merged or start > merged[-1][1]:
            merged.append([start, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    return [(start, end) for start, end in merged]


def _gaps(start, end, intervals):
    cursor = start
    result = []
    for low, high in _merge(intervals):
        low, high = max(start, low), min(end, high)
        if low > cursor:
            result.append((cursor, low))
        cursor = max(cursor, high)
    if cursor < end:
        result.append((cursor, end))
    return result


def inspect_scope(conn, site, scope, *, indexed=False, snapshot=None):
    """Return current segment work, coverage gaps, and source ambiguities."""
    start = scope["starts_at"].astimezone(UTC)
    end = scope["ends_at"].astimezone(UTC)
    camera_ids = list(dict.fromkeys(scope["camera_ids"]))
    features = scope["features"]
    if not camera_ids:
        raise ValueError("Select at least one camera")
    if not features or not set(features) <= FEATURES:
        raise ValueError("Select supported features: tracking, appearance, semantic")
    if ({"appearance", "semantic"} & set(features)) and "tracking" not in features:
        raise ValueError("Appearance and semantic work require a tracking fingerprint")

    cameras = set(
        conn.execute(
            text(
                "SELECT id FROM archive_cameras WHERE site_id=:site "
                "AND id=ANY(CAST(:ids AS uuid[]))"
            ),
            {"site": site, "ids": camera_ids},
        ).scalars()
    )
    if cameras != set(camera_ids):
        raise ValueError("One or more selected cameras do not belong to this site")

    recording_rows = (
        conn.execute(
            text(
                """
                SELECT b.camera_id,r.source_id,r.id AS revision_id,
                       r.starts_at,r.ends_at,src.adapter,src.settings,
                       rec.external_key,b.channel,
                       sf.file_bytes,sf.modified_ns,sf.revision_id AS file_revision_id,
                       sf.fingerprint,r.fingerprint AS content_fingerprint
                FROM archive_recording_revisions r
                JOIN archive_revision_status rs ON rs.revision_id=r.id
                JOIN archive_channel_bindings b ON b.id=r.binding_id
                JOIN archive_sources src ON src.site_id=r.site_id AND src.id=r.source_id
                JOIN archive_recordings rec ON rec.site_id=r.site_id
                    AND rec.id=r.recording_id
                LEFT JOIN archive_source_files sf ON sf.site_id=r.site_id
                    AND sf.source_id=r.source_id AND sf.external_key=rec.external_key
                WHERE r.site_id=:site AND b.camera_id=ANY(:cameras)
                  AND rs.available AND rs.current_revision
                  AND r.starts_at<:end AND r.ends_at>:start
                ORDER BY b.camera_id,r.starts_at,r.source_id,r.id
                """
            ),
            {"site": site, "cameras": camera_ids, "start": start, "end": end},
        )
        .mappings()
        .all()
    )
    intervals = {camera: [] for camera in camera_ids}
    source_intervals = {camera: [] for camera in camera_ids}
    usable_revisions = set()
    unavailable = []
    for row, issue in _recording_checks(recording_rows):
        if issue:
            unavailable.append(
                {
                    "camera_id": str(row["camera_id"]),
                    "revision_id": str(row["revision_id"]),
                    "reason": issue,
                }
            )
            continue
        usable_revisions.add(row["revision_id"])
        low, high = max(start, row["starts_at"]), min(end, row["ends_at"])
        if low < high:
            intervals[row["camera_id"]].append((low, high))
            source_intervals[row["camera_id"]].append(
                (low, high, row["source_id"], row["revision_id"])
            )

    conflicts = []
    for camera, values in source_intervals.items():
        values.sort(key=lambda item: (item[0], str(item[2]), str(item[3])))
        for index, left in enumerate(values):
            for right in values[index + 1 :]:
                if right[0] >= left[1]:
                    break
                if left[3] != right[3]:
                    conflicts.append(
                        {
                            "camera_id": str(camera),
                            "starts_at": max(left[0], right[0]),
                            "ends_at": min(left[1], right[1]),
                            "source_ids": sorted({str(left[2]), str(right[2])}),
                            "revision_ids": sorted({str(left[3]), str(right[3])}),
                        }
                    )
                    if len(conflicts) >= 100:
                        break
            if len(conflicts) >= 100:
                break

    coverage = []
    for camera in camera_ids:
        merged = _merge(intervals[camera])
        gaps = _gaps(start, end, merged)
        covered_seconds = sum((high - low).total_seconds() for low, high in merged)
        coverage.append(
            {
                "camera_id": str(camera),
                "requested_seconds": (end - start).total_seconds(),
                "covered_seconds": covered_seconds,
                "missing_seconds": (end - start).total_seconds() - covered_seconds,
                "gaps": [{"starts_at": low, "ends_at": high} for low, high in gaps],
            }
        )

    segment_rows = (
        conn.execute(
            text(
                """
                SELECT b.camera_id,s.id AS segment_id,s.revision_id,
                       s.starts_at,s.ends_at,r.source_id,
                       greatest(s.starts_at,:start) AS requested_start,
                       least(s.ends_at,:end) AS requested_end
                FROM archive_segments s
                JOIN archive_recording_revisions r ON r.id=s.revision_id
                JOIN archive_revision_status rs ON rs.revision_id=r.id
                JOIN archive_channel_bindings b ON b.id=r.binding_id
                WHERE s.site_id=:site AND b.camera_id=ANY(:cameras)
                  AND rs.available AND rs.current_revision
                  AND s.revision_id=ANY(CAST(:revisions AS uuid[]))
                  AND s.version='utc5-v1'
                  AND s.starts_at<:end AND s.ends_at>:start
                ORDER BY b.camera_id,s.starts_at,s.id
                LIMIT :limit
                """
            ),
            {
                "site": site,
                "cameras": camera_ids,
                "revisions": list(usable_revisions),
                "start": start,
                "end": end,
                "limit": MAX_SEGMENTS + 1,
            },
        )
        .mappings()
        .all()
    )
    if len(segment_rows) > MAX_SEGMENTS:
        raise OverflowError(
            f"Scope exceeds {MAX_SEGMENTS:,} segments. Narrow the camera or time range."
        )
    segment_ids = [row["segment_id"] for row in segment_rows]
    work_rows = []
    if segment_ids:
        filters = []
        work_params = {"site": site, "segments": segment_ids}
        for index, (stage, fingerprint) in enumerate(features.items()):
            filters.append(
                f"(stage=:stage_{index} AND fingerprint=:fingerprint_{index})"
            )
            work_params[f"stage_{index}"] = stage
            work_params[f"fingerprint_{index}"] = fingerprint
        work_rows = (
            conn.execute(
                text(
                    f"""
                    SELECT w.id,w.segment_id,w.stage,w.fingerprint,w.state,
                           w.expires,w.attempt,
                        ARRAY(SELECT d.prerequisite_work_id
                              FROM archive_work_dependencies d
                              WHERE d.site_id=w.site_id AND d.work_id=w.id)
                            AS prerequisites
                    FROM archive_feature_work w
                    WHERE site_id=:site AND segment_id=ANY(:segments)
                      AND ({" OR ".join(filters)})
                    """
                ),
                work_params,
            )
            .mappings()
            .all()
        )
    work_by_key = {
        (row["segment_id"], row["stage"], row["fingerprint"]): row for row in work_rows
    }
    if indexed:
        return _indexed_coverage(
            start,
            end,
            coverage,
            segment_rows,
            work_by_key,
            features,
            conflicts,
            unavailable,
            scope,
            snapshot,
        )
    counts = {"cached": 0, "shared": 0, "to_queue": 0}
    fresh_seconds = {stage: 0.0 for stage in features}
    for segment in segment_rows:
        for stage, fingerprint in features.items():
            work = work_by_key.get((segment["segment_id"], stage, fingerprint))
            if work and work["state"] == "complete":
                counts["cached"] += 1
            elif work and (
                work["state"] == "pending"
                or (
                    work["state"] == "leased"
                    and work["expires"]
                    and work["expires"] > datetime.now(UTC)
                )
            ):
                counts["shared"] += 1
            else:
                counts["to_queue"] += 1
                fresh_seconds[stage] += (
                    segment["ends_at"] - segment["starts_at"]
                ).total_seconds()
    return {
        "scope": {
            "camera_ids": camera_ids,
            "starts_at": start,
            "ends_at": end,
            "features": features,
        },
        "coverage": coverage,
        "source_conflicts": conflicts,
        "unavailable_recordings": unavailable[:100],
        "segments": segment_rows,
        "work_counts": counts,
        "fresh_seconds": fresh_seconds,
    }


def _indexed_coverage(
    start,
    end,
    registered,
    segments,
    jobs,
    features,
    conflicts,
    unavailable,
    scope,
    snapshot,
):
    indexed = {row["camera_id"]: [] for row in registered}
    gap_details = {camera: [] for camera in indexed}
    selected = {}
    ready = []
    for segment in segments:
        rows = [
            jobs.get((segment["segment_id"], stage, key))
            for stage, key in features.items()
        ]
        states = {row["state"] for row in rows if row}
        tracking = jobs.get(
            (segment["segment_id"], "tracking", features.get("tracking"))
        )
        members = {str(row["id"]): row["attempt"] for row in rows if row}
        complete = (
            len(members) == len(features)
            and states == {"complete"}
            and all(
                row["stage"] == "tracking" or row["prerequisites"] == [tracking["id"]]
                for row in rows
            )
        )
        camera = str(segment["camera_id"])
        low, high = segment["requested_start"], segment["requested_end"]
        if complete and (
            snapshot is None
            or all(snapshot.get(key) == attempt for key, attempt in members.items())
        ):
            indexed[camera].append((low, high))
            ready.append(segment)
            selected.update(members)
            continue
        if snapshot is not None and not any(key in snapshot for key in members):
            reason = "outside_review"
        elif {"failed", "blocked"} & states:
            reason = "failed"
        elif {"partial", "evicted"} & states:
            reason = "expired"
        elif {"pending", "leased"} & states:
            reason = "pending"
        else:
            reason = "unindexed" if snapshot is None else "index_changed"
        gap_details[camera].append(
            {"starts_at": low, "ends_at": high, "reason": reason}
        )

    coverage = []
    for entry in registered:
        camera = entry["camera_id"]
        merged = _merge(indexed[camera])
        seconds = sum((hi - lo).total_seconds() for lo, hi in merged)
        coverage.append(
            {
                **entry,
                "registered_seconds": entry["covered_seconds"],
                "covered_seconds": seconds,
                "missing_seconds": entry["requested_seconds"] - seconds,
                "gaps": [
                    {"starts_at": low, "ends_at": high}
                    for low, high in _gaps(start, end, merged)
                ],
                "searchable_intervals": [
                    {"starts_at": lo, "ends_at": hi} for lo, hi in merged
                ],
                "index_gaps": sorted(
                    gap_details[camera]
                    + [{**gap, "reason": "unavailable"} for gap in entry["gaps"]],
                    key=lambda gap: gap["starts_at"],
                ),
            }
        )
    return {
        "scope": scope,
        "coverage": coverage,
        "segments": ready,
        "indexed_work": selected,
        "source_conflicts": conflicts,
        "unavailable_recordings": unavailable[:100],
        "work_counts": {"cached": len(selected), "shared": 0, "to_queue": 0},
    }


def lease_one(conn, *, worker_id, lease_seconds=300):
    """Atomically claim one ready job, fencing stale attempts by attempt number."""
    conn.execute(
        text(
            """UPDATE archive_feature_work
            SET state='failed',expires=NULL,lease_owner=NULL
            WHERE state='leased' AND expires<=clock_timestamp() AND attempt>=3"""
        )
    )
    conn.execute(
        text(
            """UPDATE archive_attempts a
            SET finished_at=clock_timestamp(),outcome='lease_expired'
            FROM archive_feature_work w
            WHERE a.work_id=w.id AND a.number=w.attempt
              AND a.finished_at IS NULL AND w.state='failed' AND w.attempt>=3"""
        )
    )
    conn.execute(
        text(
            """UPDATE archive_feature_work dependent
            SET state='blocked'
            FROM archive_work_dependencies dependency
            JOIN archive_feature_work prerequisite
              ON prerequisite.site_id=dependency.site_id
             AND prerequisite.id=dependency.prerequisite_work_id
            WHERE dependency.site_id=dependent.site_id
              AND dependency.work_id=dependent.id
              AND dependent.state='pending' AND prerequisite.state='failed'
              AND prerequisite.attempt>=3"""
        )
    )
    return (
        conn.execute(
            text(
                """
            WITH candidate AS (
                SELECT w.site_id,w.id
                FROM archive_feature_work w
                WHERE (w.state IN ('pending','partial','evicted')
                       OR (w.state='failed' AND w.attempt<3)
                       OR (w.state='leased' AND w.expires<=clock_timestamp()
                           AND w.attempt<3))
                  AND NOT EXISTS (
                    SELECT 1 FROM archive_segments segment
                    JOIN archive_recording_revisions revision
                      ON revision.id=segment.revision_id
                    JOIN archive_channel_bindings binding
                      ON binding.id=revision.binding_id
                    JOIN archive_index_resets reset
                      ON reset.site_id=w.site_id AND reset.camera_id=binding.camera_id
                    WHERE segment.id=w.segment_id AND reset.held
                  )
                  AND EXISTS (
                    SELECT 1 FROM archive_request_work rw
                    JOIN archive_processing_requests rq ON rq.id=rw.request_id
                    JOIN archive_sites site ON site.id=rw.site_id
                    LEFT JOIN archive_index_schedules schedule
                      ON schedule.id=rq.schedule_id
                    LEFT JOIN archive_index_camera_pauses pause
                      ON pause.site_id=rw.site_id AND pause.camera_id=schedule.camera_id
                    WHERE rw.site_id=w.site_id AND rw.work_id=w.id AND rw.active
                      AND (rq.schedule_id IS NULL OR
                           (NOT site.indexing_paused AND pause.camera_id IS NULL)))
                  AND NOT EXISTS (
                    SELECT 1 FROM archive_work_dependencies d
                    JOIN archive_feature_work prerequisite
                      ON prerequisite.site_id=d.site_id
                     AND prerequisite.id=d.prerequisite_work_id
                    WHERE d.site_id=w.site_id AND d.work_id=w.id
                      AND prerequisite.state<>'complete')
                ORDER BY EXISTS (
                    SELECT 1 FROM archive_request_work rw
                    JOIN archive_processing_requests q ON q.id=rw.request_id
                    WHERE rw.work_id=w.id AND rw.active AND q.schedule_id IS NULL
                ) DESC,w.priority DESC,w.queued_at,w.id
                LIMIT 1 FOR UPDATE OF w SKIP LOCKED
            ), claimed AS (
                UPDATE archive_feature_work w
                SET state='leased',attempt=w.attempt+1,
                    expires=clock_timestamp() + (:lease_seconds * interval '1 second'),
                    lease_owner=:worker_id
                FROM candidate c
                WHERE w.site_id=c.site_id AND w.id=c.id
                RETURNING w.site_id,w.id,w.segment_id,w.stage,w.fingerprint,
                          w.attempt,w.expires,w.lease_owner
            ), old_attempt AS (
                UPDATE archive_attempts a
                SET finished_at=clock_timestamp(),outcome='lease_expired'
                FROM claimed c
                WHERE a.work_id=c.id AND a.number=c.attempt-1
                  AND a.finished_at IS NULL
                RETURNING a.work_id
            ), new_attempt AS (
                INSERT INTO archive_attempts(site_id,work_id,number,worker_id)
                SELECT site_id,id,attempt,lease_owner FROM claimed
                RETURNING work_id,number
            )
            SELECT c.site_id,c.id AS work_id,c.segment_id,c.stage,c.fingerprint,
                   c.attempt,c.expires,c.lease_owner,s.revision_id,s.starts_at,s.ends_at,
                   r.starts_at AS recording_starts_at,r.ends_at AS recording_ends_at,
                   r.recording_id,r.source_id,rec.external_key,b.camera_id,b.channel,
                   src.adapter,src.settings,sf.file_bytes,sf.modified_ns,
                   sf.fingerprint AS source_fingerprint,
                   r.fingerprint AS content_fingerprint
            FROM claimed c
            JOIN new_attempt a ON a.work_id=c.id AND a.number=c.attempt
            JOIN archive_segments s ON s.site_id=c.site_id AND s.id=c.segment_id
            JOIN archive_recording_revisions r ON r.site_id=s.site_id
                AND r.id=s.revision_id
            JOIN archive_recordings rec ON rec.site_id=r.site_id
                AND rec.id=r.recording_id
            JOIN archive_channel_bindings b ON b.site_id=r.site_id
                AND b.id=r.binding_id
            JOIN archive_sources src ON src.site_id=r.site_id AND src.id=r.source_id
            JOIN archive_source_files sf ON sf.site_id=r.site_id
                AND sf.source_id=r.source_id AND sf.external_key=rec.external_key
            """
            ),
            {"lease_seconds": lease_seconds, "worker_id": worker_id},
        )
        .mappings()
        .one_or_none()
    )
