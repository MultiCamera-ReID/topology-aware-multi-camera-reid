"""Audit one V2 request without writing to the DB. For demo-sized scopes only."""
import argparse
import collections
from datetime import datetime
import json
from pathlib import Path, PurePosixPath
import subprocess
import uuid

SQL = """
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '90s';
SELECT json_build_object('kind','plan','site',q.site_id,'scope',p.scope,
 'persisted',q.state,'finished',q.finished_at,'background',q.schedule_id IS NOT NULL,
 'delete_queue',(SELECT count(*) FROM archive_cache_file_deletions d WHERE d.site_id=q.site_id),
 'pgvector',(SELECT extversion FROM pg_extension WHERE extname='vector'))
 FROM archive_processing_requests q JOIN archive_processing_plans p
 ON p.site_id=q.site_id AND p.id=q.plan_id WHERE q.id=:'req'::uuid;
SELECT json_build_object('kind','work','segment',s.id,'camera',b.camera_id,
 'start',s.starts_at,'end',s.ends_at,'stage',w.stage,'state',w.state,
 'active',rw.active,'outputs',w.output_count,'fingerprint',w.fingerprint,
 'current',rs.available AND rs.current_revision,'attempt',w.attempt)
 FROM archive_request_work rw JOIN archive_feature_work w ON w.id=rw.work_id AND w.site_id=rw.site_id
 JOIN archive_segments s ON s.id=w.segment_id AND s.site_id=w.site_id
 JOIN archive_recording_revisions r ON r.id=s.revision_id AND r.site_id=s.site_id
 JOIN archive_channel_bindings b ON b.id=r.binding_id AND b.site_id=r.site_id
 LEFT JOIN archive_revision_status rs ON rs.revision_id=r.id AND rs.site_id=r.site_id
 WHERE rw.request_id=:'req'::uuid;
SELECT json_build_object('kind','media','locator',m.locator)
 FROM archive_request_work rw JOIN archive_feature_work w ON w.id=rw.work_id AND w.site_id=rw.site_id
 JOIN archive_tracks t ON t.work_id=w.id AND t.site_id=w.site_id
 JOIN archive_observations o ON o.track_id=t.id AND o.site_id=t.site_id
 JOIN archive_media m ON m.observation_id=o.id AND m.site_id=o.site_id
 WHERE rw.request_id=:'req'::uuid AND w.stage='tracking';
ROLLBACK;
"""


def seconds(spans):
    total = 0.0
    last = None
    for start, end in sorted(spans):
        if end <= start:
            continue
        if last is None or start > last:
            last = start
        if end > last:
            total += (end - last).total_seconds()
            last = end
    return total


def coverage(plan, work):
    scope = plan["scope"]
    cameras = {str(c): [] for c in scope["camera_ids"]}
    stages = {"tracking", "appearance", "semantic"}
    start, end = [datetime.fromisoformat(scope[k]) for k in ("starts_at", "ends_at")]
    required = (end - start).total_seconds()
    if required <= 0 or not cameras or not stages.issubset(scope["features"]):
        raise ValueError("Expected a three-stage search over a positive interval")
    segments = collections.defaultdict(list)
    states, counts = collections.Counter(), collections.Counter()
    for row in work:
        segments[row["segment"]].append(row)
        states[row["stage"]+"/"+row["state"]] += 1
        if row["state"] == "complete":
            counts[row["stage"]] += row["outputs"] or 0
    bad = []
    empty = 0
    for key, rows in segments.items():
        row = rows[0]
        if not (len(rows) == 3 and {r["stage"] for r in rows} == stages and
                row["camera"] in cameras and
                all(r["state"] == "complete" and r["current"] and
                    r["fingerprint"] == scope["features"][r["stage"]] for r in rows)):
            bad.append(key)
            continue
        empty += int(all(r["outputs"] == 0 for r in rows))
        cameras[row["camera"]].append((max(start, datetime.fromisoformat(row["start"])),
                                       min(end, datetime.fromisoformat(row["end"]))))
    measured = {cam: seconds(spans) for cam, spans in cameras.items()}
    return dict(site=plan["site"], persisted_state=plan["persisted"], pgvector=plan["pgvector"],
                site_delete_queue=plan["delete_queue"], states=dict(states), output_counts=dict(counts),
                active_links=sum(bool(r["active"]) for r in work), mapped_segments=len(segments),
                segments_with_all_three_zero_outputs=empty, invalid_or_incomplete=len(bad),
                first_invalid_segments=bad[:5], requested_camera_s=len(cameras)*required,
                complete_current_camera_s=sum(measured.values()),
                uncovered_by_camera_s={cam: required-v for cam, v in measured.items() if v < required},
                overlapping_complete_intervals_s=sum(
                    sum(max(0, (b-a).total_seconds()) for a,b in spans)-measured[cam]
                    for cam,spans in cameras.items()),
                note="Database flags and time union only. Check source signatures, descriptor contents, evidence, conflicts and labels independently. Counts include whole mapped segments.")


def media_check(root, site, locators):
    from PIL import Image
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Point --artifacts at the artifacts folder")
    site_root = (root / "v2_media" / site).resolve()
    site_root.relative_to(root)
    errors = collections.Counter()
    samples = []
    size = 0
    distinct = set(locators)
    for loc in sorted(distinct):
        try:
            rel = PurePosixPath(loc)
            if rel.parts[:2] != ("v2_media", site) or ".." in rel.parts or "\\" in loc:
                raise ValueError("Unexpected locator")
            path = (root / Path(*rel.parts)).resolve()
            path.relative_to(site_root)
            with Image.open(path) as im:
                if im.format != "JPEG":
                    raise ValueError("Unexpected media type")
                im.load()
            size += path.stat().st_size
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            errors[type(exc).__name__] += 1
            if len(samples) < 5:
                samples.append(loc)
    return dict(rows=len(locators), distinct=len(distinct), verified_logical_bytes=size,
                errors=dict(errors), first_failures=samples)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("container", help="Existing postgres container name")
    p.add_argument("request", type=uuid.UUID)
    p.add_argument("--artifacts", type=Path, help="Check JPEGs in this host artifacts directory")
    a = p.parse_args()
    cmd = ["docker", "exec", "-i", a.container, "sh", "-c",
           'exec psql -X -qAt -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v req="$1"',
           "audit", str(a.request)]
    result = subprocess.run(cmd, input=SQL, text=True, encoding="utf-8",
                            stdout=subprocess.PIPE, check=True, timeout=300)
    data = collections.defaultdict(list)
    for line in result.stdout.splitlines():
        row = json.loads(line)
        data[row["kind"]].append(row)
    if len(data["plan"]) != 1:
        p.error("Request missing or ambiguous in selected container database")
    plan = data["plan"][0]
    report = coverage(plan, data["work"])
    locators = [row["locator"] for row in data["media"]]
    report["media_rows"] = len(locators)
    report["distinct_locators"] = len(set(locators))
    if a.artifacts:
        report["host"] = media_check(a.artifacts, plan["site"], locators)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
