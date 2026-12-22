"""Validation-only diagnosis of frozen tracks and spatial association."""

from collections import Counter, defaultdict
from math import ceil, floor

from app.evaluation.identity import changes, ratio


def crop_failure(track, cfg):
    if track["exclusion"] is None:
        return "represented"
    width = height = False
    for obs in track["observations"]:
        x, y, r, b = obs["detection"]["box"]
        w = min(obs["width"], ceil(r)) - max(0, floor(x))
        h = min(obs["height"], ceil(b)) - max(0, floor(y))
        width |= w >= cfg["min_width"]
        height |= h >= cfg["min_height"]
    if not width and not height:
        return "both_small"
    if not width:
        return "too_narrow"
    if not height:
        return "too_short"
    return "no_joint_sample"


def diagnose(members, cameras, counts, hits, truth, coverage, journeys):
    matched = sum(h.total() for h in hits.values())
    total = sum(counts.values()) + sum(t.total() for t in truth.values())
    correct = sum(max(h.values(), default=0) for h in hits.values())
    pieces = Counter((cameras[k], pid) for k in counts for pid in hits[k])
    summary = defaultdict(Counter)
    for k, n in counts.items():
        row = summary[coverage[k]]
        row.update(
            tracks=1,
            boxes=n,
            matched=hits[k].total(),
            mixed=int(len(hits[k]) > 1),
            unmatched=int(not hits[k]),
        )
    links = defaultdict(Counter)
    recovered = set()
    for journey in journeys:
        for link in journey["links"]:
            a, b = link["a"], link["b"]
            reason = link["components"]["reason"]
            for k in (a, b):
                if coverage[k] != "represented":
                    recovered.add(k)
            if len(hits[a]) != 1 or len(hits[b]) != 1:
                result = "uncertain"
            elif hits[a].keys() == hits[b].keys():
                result = "correct"
            else:
                result = "wrong"
            links[reason][result] += 1
    return dict(
        crop_groups=summary,
        edge_support=links,
        linked_without_vector=len(recovered),
        matched_without_vector=sum(hits[k].total() for k in recovered),
        same_camera_reference_groups=len(pieces),
        fragmented_groups=sum(n > 1 for n in pieces.values()),
        minority_boxes=matched - correct,
        perfect_grouping_f1_bound=ratio(2 * correct, total),
        unrestricted_box_f1_bound=ratio(2 * matched, total),
        differences={
            k: changes(members["original"], members[k], cameras, hits)
            for k in ("feasible", "represented", "combined")
        },
    )
