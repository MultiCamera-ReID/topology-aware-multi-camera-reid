"""Deterministic association of run-local tracklets, independent of annotations."""

import gzip
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from tempfile import TemporaryFile

import numpy as np

from app.topology.scoring import View, score
from app.topology.versions import ESTIMATED

VARIANTS = {
    "appearance": {},
    "generic": dict(generic=True),
    "adjacency": dict(adjacency=True),
    "timing": dict(timing=True),
    "combined": dict(generic=True, adjacency=True, timing=True),
}
# Fixed engineering defaults, not fitted to validation labels.
MIN_SCORE = 0.85
MARGIN = 0.01
LINK_POLICY = "route-supported-v1"


@dataclass(frozen=True)
class Segment:
    key: str
    run: str
    encoder: str
    view: View
    vector: np.ndarray | None


def partition(members):
    groups = defaultdict(list)
    for key, identity in members.items():
        groups[identity].append(key)
    return sorted(sorted(group) for group in groups.values())


def incompatible(graph, a, b):
    if not a.timed or not b.timed:
        return True
    span = min(a.end, b.end) - max(a.start, b.start)
    if a.camera == b.camera:
        return span >= 0
    if graph is None:
        return False
    first, second = sorted((a, b), key=lambda v: (v.start + v.end, v.camera))
    edit = graph.get_edge_data(first.camera, second.camera, {}).get("override")
    if edit:
        return edit["kind"] == "blocked" or (
            edit["kind"] != "overlap"
            and span > graph.graph["config"]["clock_tolerance_s"]
        )
    if graph.graph.get("version") == ESTIMATED:
        # Missing overlap observations cannot establish non-overlap.
        return False
    if span <= graph.graph["config"]["clock_tolerance_s"]:
        return False
    return any(
        graph.has_edge(i, j)
        and not graph[i][j].get("override")
        and not graph[i][j]["overlap"]
        for i, j in ((a.camera, b.camera), (b.camera, a.camera))
    )


def link_barrier(graph, a, b):
    """A searchable candidate can still lack evidence for a shared identity."""
    if not a.timed or not b.timed:
        return "missing_time"
    if incompatible(graph, a, b):
        return "overlap_conflict"
    if a.camera == b.camera:
        return None
    first, second = sorted((a, b), key=lambda v: (v.start + v.end, v.camera))
    edge = graph.get_edge_data(first.camera, second.camera)
    if edge is None:
        return "unknown_route"
    if edge.get("override"):
        return None  # Speed and time bounds are enforced by the combined matrix.
    if graph.graph.get("version") == ESTIMATED:
        if edge["uncertainty"] == "high":
            return "weak_route"
        gap = second.start - first.end
        tol = graph.graph["config"]["clock_tolerance_s"]
        if gap < -tol and not edge["overlap"]:
            return "unknown_overlap"
        if gap > tol and not edge.get("seconds"):
            return "unknown_travel_time"
    return None


def resolve(
    graph,
    tracks,
    matrix,
    spatial=None,
    *,
    strict=False,
    trace=None,
    min_score=None,
    margin=None,
):
    """Mutual best per camera pair, followed by constrained component merging."""
    floor = MIN_SCORE if min_score is None else float(min_score)
    gap = MARGIN if margin is None else float(margin)
    if not 0.0 <= floor <= 1.0 or not 0.0 <= gap <= 1.0:
        raise ValueError("Association thresholds must lie in [0, 1]")
    cams = np.array([t.view.camera for t in tracks])
    barriers = {}
    if strict:
        matrix = matrix.copy()
        for i, row in enumerate(matrix):
            for j in np.flatnonzero(row[i + 1 :] >= floor) + i + 1:
                reason = link_barrier(graph, tracks[i].view, tracks[j].view)
                if reason:
                    barriers[i, j] = reason
                    matrix[i, j] = matrix[j, i] = -np.inf
    choices = {}
    ambiguous = set()
    for cam in sorted(set(cams)):
        ix = np.flatnonzero(cams == cam)
        for i, row in enumerate(matrix[:, ix]):
            best = row.argmax()
            if row[best] < floor:
                continue
            if len(ix) > 1 and row[best] - np.partition(row, -2)[-2] < gap:
                ambiguous.add((i, cam))
            else:
                choices[i, cam] = int(ix[best])
    edges = sorted(
        (-matrix[i, j], i, j)
        for (i, _), j in choices.items()
        if i < j and choices.get((j, cams[i])) == i
    )
    # Repeated ground agreement can bridge separate visits. Only simultaneous
    # rivals compete for these links. Ordinary appearance choices stay mutual.
    extra = set()
    if spatial:
        eligible = defaultdict(list)
        for i, j in sorted(spatial):
            if matrix[i, j] >= floor:
                eligible[i, cams[j]].append(j)
                eligible[j, cams[i]].append(i)

        def wins(i, j):
            return all(
                k == j
                or not incompatible(graph, tracks[j].view, tracks[k].view)
                or matrix[i, j] - matrix[i, k] >= gap
                for k in eligible[i, cams[j]]
            )

        for i, j in spatial:
            if matrix[i, j] >= floor and wins(i, j) and wins(j, i):
                extra.add((-matrix[i, j], i, j))
        edges = sorted(extra | {edge for edge in edges if edge[1:] not in spatial})
    spatial_winners = {(i, j) for _, i, j in extra}
    groups = [{i} for i in range(len(tracks))]
    reasons = {}
    for _, i, j in edges:
        left, right = groups[i], groups[j]
        if left is right:
            reasons[i, j] = "redundant"
            continue
        if any(
            incompatible(graph, tracks[x].view, tracks[y].view)
            or (cams[x] != cams[y] and not np.isfinite(matrix[x, y]))
            or (
                strict
                and cams[x] != cams[y]
                and (
                    matrix[x, y] < floor
                    or (
                        ((x, cams[y]) in ambiguous or (y, cams[x]) in ambiguous)
                        and (min(x, y), max(x, y)) not in spatial_winners
                    )
                )
            )
            for x in left
            for y in right
        ):
            reasons[i, j] = "component_conflict"
            continue
        merged = left | right
        for k in merged:
            groups[k] = merged
        reasons[i, j] = "accepted"
    members = {
        t.key: f"{t.run}-g{min(groups[i]) + 1:06d}" for i, t in enumerate(tracks)
    }

    def decision(i, j):
        if (i, j) in barriers:
            return barriers[i, j]
        if not np.isfinite(matrix[i, j]):
            return "filtered"
        if matrix[i, j] < floor:
            return "below_floor"
        if (i, j) in reasons:
            return reasons[i, j]
        if spatial and (i, j) in spatial:
            return "spatial_competition"
        if (i, cams[j]) in ambiguous or (j, cams[i]) in ambiguous:
            return "ambiguous"
        return "not_mutual"

    if trace is not None:
        # Persist the sparse exceptions to non-mutual decisions for map reviews.
        trace["attempts"] = {tracks[i].key: {} for i, _ in reasons}
        for (i, j), reason in reasons.items():
            trace["attempts"][tracks[i].key][tracks[j].key] = reason
        trace["ambiguous"] = {}
        for i, cam in sorted(ambiguous):
            trace["ambiguous"].setdefault(tracks[i].key, []).append(int(cam))
    return members, decision


def associate(graph, segments, out, ground_pairs=None):
    tracks = sorted(segments, key=lambda t: t.key)
    if len({t.key for t in tracks}) != len(tracks):
        raise ValueError("Expected unique nonempty track keys")
    if len({(t.run, t.encoder) for t in tracks}) > 1:
        raise ValueError("Mixed runs or encoder versions")
    for t in tracks:
        if t.view.camera not in graph or (
            t.vector is not None
            and (
                t.vector.ndim != 1
                or not np.isclose(np.linalg.norm(t.vector), 1, atol=1e-5)
            )
        ):
            raise ValueError("Invalid camera or descriptor")
    n = len(tracks)
    variants = list(VARIANTS)
    spatial = set()
    if ground_pairs is not None:
        from app.association.spatial import apply_ground

        variants.extend(["original", "feasible", "represented"])
    matrices = {k: np.full((n, n), -np.inf) for k in variants}
    available = [i for i, t in enumerate(tracks) if t.vector is not None]
    reasons = Counter()
    with TemporaryFile(mode="w+t", encoding="utf8", dir=out) as stream:
        for i, j in combinations(
            range(n) if ground_pairs is not None else available, 2
        ):
            a, b = tracks[i], tracks[j]
            if a.view.camera == b.view.camera:
                continue
            measured = (
                ground_pairs.get((a.key, b.key)) if ground_pairs is not None else None
            )
            represented = a.vector is not None and b.vector is not None
            if not represented and not measured:
                continue
            cosine = float(np.clip(a.vector @ b.vector, -1, 1)) if represented else None
            details = {}
            for variant, options in VARIANTS.items():
                detail = score(
                    graph, a.view, b.view, cosine if represented else 0.0, **options
                )
                if not represented:
                    detail.update(score=None, reason="no_descriptor")
                details[variant] = [detail["score"], detail["reason"]]
                if variant == "combined":
                    d = detail
            if ground_pairs is not None:
                details["original"] = details["combined"].copy()
                if incompatible(graph, a.view, b.view):
                    d.update(score=None, reason="incompatible")
                details["feasible"] = [d["score"], d["reason"]]
                if measured and d["reason"] != "incompatible":
                    if apply_ground(
                        graph, a.view, b.view, measured, cosine, d, MIN_SCORE
                    ):
                        spatial.add((i, j))
                details["combined"] = [d["score"], d["reason"]]
                details["represented"] = (
                    details["combined"].copy()
                    if represented
                    else [None, "no_descriptor"]
                )
            for name, (value, _) in details.items():
                if value is not None:
                    matrices[name][i, j] = matrices[name][j, i] = value
            reasons[d["reason"]] += 1
            row = dict(i=i, j=j, cosine=cosine, components=d, variants=details)
            stream.write(json.dumps(row, allow_nan=False) + "\n")
        results = {
            v: resolve(
                graph,
                tracks,
                m,
                spatial if v in ("combined", "represented") else None,
                strict=v in ("combined", "represented"),
            )
            for v, m in matrices.items()
        }
        memberships = {k: r[0] for k, r in results.items()}
        stream.seek(0)
        counts = {v: Counter() for v in variants}
        with gzip.open(out / "decisions.jsonl.gz", "wt", compresslevel=1) as f:
            for line in stream:
                row = json.loads(line)
                i, j = row.pop("i"), row.pop("j")
                row.update(a=tracks[i].key, b=tracks[j].key, graph=graph.graph["id"])
                for v, (_, decision) in results.items():
                    action = decision(i, j)
                    counts[v][action] += 1
                    row["variants"][v].append(action)
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
    (out / "memberships.json").write_text(json.dumps(memberships, indent=2))
    return memberships, dict(
        actions=counts,
        link_policy=LINK_POLICY,
        combined_reasons=reasons,
        tracks=n,
        without_descriptor=n - len(available),
        floor=MIN_SCORE,
        margin=MARGIN,
        graph=graph.graph["id"],
    )
