"""Compare V2 appearance-only and topology-aware links on SCOUT annotations."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from uuid import UUID

from app.association.archive import associate_results
from app.association.policy import resolve_archive_policy
from app.reid.registry import archive_identity
from app.storage.database import get_session_factory
from sqlalchemy import text


def vector(value):
    if value is None:
        return None
    return [float(item) for item in value.strip("[]").split(",")]


def annotations(path):
    result = defaultdict(list)
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            fields = [part.strip() for part in line.split(",")]
            if len(fields) < 6:
                continue
            frame, identity = int(fields[0]), int(fields[1])
            x, y, width, height = map(float, fields[2:6])
            result[frame].append((identity, (x, y, x + width, y + height)))
    return result


def overlap(a, b):
    left = max(a[0], b[0])
    top = max(a[1], b[1])
    right = min(a[2], b[2])
    bottom = min(a[3], b[3])
    intersection = max(0, right - left) * max(0, bottom - top)
    area_a = max(0, a[2] - a[0]) * max(0, a[3] - a[1])
    area_b = max(0, b[2] - b[0]) * max(0, b[3] - b[1])
    union = area_a + area_b - intersection
    return intersection / union if union > 0 else 0


def labels(observations, camera_index, annotation_root):
    cache = {
        camera: annotations(annotation_root / f"cam_{index}.txt")
        for camera, index in camera_index.items()
    }
    votes = defaultdict(Counter)
    matched = Counter()
    for row in observations:
        camera = row["camera_id"]
        detection = row["box"]
        candidates = cache[camera].get(row["frame"], [])
        if not candidates:
            continue
        identity, quality = max(
            ((identity, overlap(detection, box)) for identity, box in candidates),
            key=lambda item: item[1],
        )
        if quality >= 0.5:
            votes[row["track_id"]][identity] += 1
            matched[row["track_id"]] += 1
    result = {}
    purity = {}
    for track_id, counts in votes.items():
        identity, count = counts.most_common(1)[0]
        ratio = count / matched[track_id]
        if count >= 3 and ratio >= 0.5:
            result[track_id] = identity
            purity[track_id] = ratio
    return result, purity


def pair_metrics(rows, labels_by_track, group_key):
    camera = [row["camera"] for row in rows]
    group = [row[group_key] for row in rows]
    identity = [labels_by_track.get(row["track_id"]) for row in rows]
    predicted, expected = set(), set()
    for i, j in combinations(range(len(rows)), 2):
        if camera[i] == camera[j]:
            continue
        if group[i] == group[j]:
            predicted.add((i, j))
        if identity[i] is not None and identity[i] == identity[j]:
            expected.add((i, j))
    true_positive = len(predicted & expected)
    precision = true_positive / len(predicted) if predicted else 0.0
    recall = true_positive / len(expected) if expected else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "predicted_cross_camera_pairs": len(predicted),
        "ground_truth_cross_camera_pairs": len(expected),
        "correct_pairs": true_positive,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def evaluate(request_id, annotation_root):
    session = get_session_factory()()
    try:
        request = (
            session.execute(
                text("""SELECT q.site_id,q.plan_id,p.topology_revision,p.scope
            FROM archive_processing_requests q
            JOIN archive_processing_plans p ON p.site_id=q.site_id AND p.id=q.plan_id
            WHERE q.id=:request"""),
                {"request": request_id},
            )
            .mappings()
            .one()
        )
        site = request["site_id"]
        appearance_key = (
            (request["scope"] or {}).get("features", {}).get("appearance", "")
        )
        model_fingerprint, preprocessing = archive_identity(appearance_key)
        appearance_model = session.execute(
            text("""SELECT id FROM archive_model_versions
            WHERE site_id=:site AND dimensions=1280
              AND fingerprint=:fingerprint
              AND preprocessing=:preprocessing
              AND metric='cosine'"""),
            {
                "site": site,
                "fingerprint": model_fingerprint,
                "preprocessing": preprocessing,
            },
        ).scalar_one_or_none()
        if appearance_model is None:
            raise ValueError("This request has no completed appearance feature model")
        rows = (
            session.execute(
                text("""SELECT t.id AS track_id,t.local_key AS track_key,
              camera.id::text AS camera_id,camera.name AS camera,
              segment.starts_at+t.start_us*interval '1 microsecond' AS track_start,
              segment.starts_at+t.end_us*interval '1 microsecond' AS track_end,
              recording.clock_revision,embedding.embedding::text AS appearance_vector
            FROM archive_request_work subscription
            JOIN archive_feature_work tracking ON tracking.site_id=subscription.site_id
              AND tracking.id=subscription.work_id AND tracking.stage='tracking'
              AND tracking.state='complete'
            JOIN archive_work_dependencies dependency
              ON dependency.site_id=tracking.site_id
             AND dependency.prerequisite_work_id=tracking.id
            JOIN archive_feature_work appearance
              ON appearance.site_id=dependency.site_id
              AND appearance.id=dependency.work_id AND appearance.stage='appearance'
              AND appearance.state='complete'
            JOIN archive_segments segment ON segment.site_id=tracking.site_id
              AND segment.id=tracking.segment_id
            JOIN archive_recording_revisions recording
              ON recording.site_id=segment.site_id
              AND recording.id=segment.revision_id
            JOIN archive_channel_bindings binding ON binding.site_id=recording.site_id
              AND binding.id=recording.binding_id
            JOIN archive_cameras camera ON camera.site_id=binding.site_id
              AND camera.id=binding.camera_id
            JOIN archive_tracks t
              ON t.site_id=tracking.site_id AND t.work_id=tracking.id
            JOIN archive_appearance_vectors embedding ON embedding.site_id=t.site_id
              AND embedding.owner_id=t.id AND embedding.model_id=:model
            WHERE subscription.site_id=:site AND subscription.request_id=:request
              AND subscription.active ORDER BY camera.name,t.id"""),
                {"site": site, "request": request_id, "model": appearance_model},
            )
            .mappings()
            .all()
        )
        if not rows:
            raise ValueError("No tracklets with appearance vectors were found")
        rows = [
            {**dict(row), "appearance_vector": vector(row["appearance_vector"])}
            for row in rows
        ]
        cameras = (
            session.execute(
                text("SELECT id::text FROM archive_cameras WHERE site_id=:site"),
                {"site": site},
            )
            .scalars()
            .all()
        )
        topology = session.execute(
            text("""SELECT edges FROM archive_topology_revisions
            WHERE site_id=:site AND revision=:revision"""),
            {"site": site, "revision": request["topology_revision"] or 0},
        ).scalar_one_or_none()
        observations = (
            session.execute(
                text("""SELECT camera.id::text AS camera_id,t.id AS track_id,
              o.frame,(o.evidence->'box')::text AS box
            FROM archive_request_work subscription
            JOIN archive_feature_work tracking ON tracking.site_id=subscription.site_id
              AND tracking.id=subscription.work_id AND tracking.stage='tracking'
              AND tracking.state='complete'
            JOIN archive_segments segment ON segment.site_id=tracking.site_id
              AND segment.id=tracking.segment_id
            JOIN archive_recording_revisions recording
              ON recording.site_id=segment.site_id
              AND recording.id=segment.revision_id
            JOIN archive_channel_bindings binding ON binding.site_id=recording.site_id
              AND binding.id=recording.binding_id
            JOIN archive_cameras camera ON camera.site_id=binding.site_id
              AND camera.id=binding.camera_id
            JOIN archive_tracks t
              ON t.site_id=tracking.site_id AND t.work_id=tracking.id
            JOIN archive_observations o ON o.site_id=t.site_id AND o.track_id=t.id
            WHERE subscription.site_id=:site AND subscription.request_id=:request
              AND subscription.active"""),
                {"site": site, "request": request_id},
            )
            .mappings()
            .all()
        )
        camera_index = {}
        for camera_id, name in session.execute(
            text("SELECT id::text,name FROM archive_cameras WHERE site_id=:site"),
            {"site": site},
        ):
            camera_index[camera_id] = int(name.rsplit(" ", 1)[1])
    finally:
        session.close()

    obs_rows = [{**dict(row), "box": json.loads(row["box"])} for row in observations]
    gt_labels, purity = labels(obs_rows, camera_index, annotation_root)
    policy = resolve_archive_policy(model_fingerprint)
    associated, summary = associate_results(
        rows,
        cameras,
        topology or [],
        request["topology_revision"] or 0,
        request_id,
        encoder=f"{model_fingerprint}:{preprocessing}",
        policy=policy,
    )
    return {
        "request_id": str(request_id),
        "topology_revision": request["topology_revision"] or 0,
        "tracklets": len(associated),
        "ground_truth_labeled_tracklets": len(gt_labels),
        "unlabeled_tracklets": len(associated) - len(gt_labels),
        "mean_track_identity_purity": (
            sum(purity.values()) / len(purity) if purity else None
        ),
        "appearance_only": pair_metrics(associated, gt_labels, "appearance_group"),
        "topology_aware": pair_metrics(associated, gt_labels, "topology_group"),
        "association_comparison": summary,
        "limitations": [
            "Ground truth uses per-frame MOT box matches with IoU >= 0.50.",
            "Only tracks with at least three matched observations and majority "
            "identity purity >= 0.50 are labeled.",
            "This evaluates the selected archive scope and is not a held-out "
            "sequence-level production estimate.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request_id", type=UUID)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args.request_id, args.annotations)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, indent=2, allow_nan=False))
