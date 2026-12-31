"""Explainable archive-track association and appearance-only comparison."""

from datetime import datetime
from math import isfinite

import networkx as nx
import numpy as np

from app.association.policy import classify_confidence
from app.association.resolve import Segment, resolve
from app.topology.scoring import View, score
from app.topology.versions import MANUAL, scoring_config


def _time(value):
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _active(edge, when):
    start = edge.get("effective_from")
    end = edge.get("effective_to")
    if start and when < _time(start):
        return False
    if end and when >= _time(end):
        return False
    return True


def _graph(camera_ids, edges, when=None, permanent_only=False):
    ordered = sorted({str(camera) for camera in camera_ids})
    camera_index = {camera: index for index, camera in enumerate(ordered)}
    graph = nx.DiGraph()
    graph.graph.update(
        version=MANUAL,
        config=scoring_config(range(len(ordered))),
        id="site-topology",
    )
    graph.add_nodes_from(range(len(ordered)))
    for edge in edges:
        source = str(edge["source_camera_id"])
        target = str(edge["target_camera_id"])
        if source not in camera_index or target not in camera_index:
            continue
        if permanent_only and (edge.get("effective_from") or edge.get("effective_to")):
            continue
        if when is not None and not _active(edge, when):
            continue
        overlap = edge["relationship"] == "overlap"
        data = {
            "overlap": overlap,
            "adjacent": True,
            "uncertainty": edge.get("uncertainty", "high"),
            "seconds": edge.get("travel_seconds"),
        }
        a, b = camera_index[source], camera_index[target]
        graph.add_edge(a, b, **data)
        if overlap:
            graph.add_edge(b, a, **data)
    return graph, camera_index


def rank_reference(reference, candidates, edges):
    """Apply the same soft topology scoring to a single reference shortlist."""
    graph = None
    if edges is not None:
        cameras = [reference["camera_id"], *(item["camera_id"] for item in candidates)]
        graph, camera_index = _graph(cameras, edges, permanent_only=True)
        has_timed_edges = any(
            edge.get("effective_from") or edge.get("effective_to") for edge in edges
        )

    def view(row):
        return View(
            camera_index[str(row["camera_id"])],
            row["track_start"].timestamp(),
            row["track_end"].timestamp(),
        )

    anchor = view(reference) if graph is not None else None
    ranked = []
    for candidate in candidates:
        cosine = float(candidate["similarity"])
        if not isfinite(cosine):
            continue
        base = (min(1.0, max(-1.0, cosine)) + 1) / 2
        detail = {
            "score": base,
            "reason": "appearance_only" if anchor is None else "same_camera",
            "time": None,
        }
        if anchor is not None and reference["camera_id"] != candidate["camera_id"]:
            other = view(candidate)
            first = min((anchor, other), key=lambda v: (v.start + v.end, v.camera))
            when = datetime.fromtimestamp(first.end, tz=reference["observed_at"].tzinfo)
            pair_graph = (
                _graph(cameras, edges, when=when)[0] if has_timed_edges else graph
            )
            detail = score(
                pair_graph,
                anchor,
                other,
                cosine,
                adjacency=True,
                timing=bool(reference["clock_revision"])
                and reference["clock_revision"] == candidate["clock_revision"],
            )
        rank = detail["score"] if detail["score"] is not None else base
        ranked.append(
            {
                **candidate,
                "topology_score": rank,
                "topology_reason": detail["reason"],
                "timing_used": detail["time"] is not None,
            }
        )
    return sorted(
        ranked,
        key=lambda row: (
            -row["topology_score"],
            row["observed_at"],
            str(row["track_id"]),
        ),
    )


def associate_results(
    rows,
    camera_ids,
    topology_edges,
    topology_revision,
    request_id,
    *,
    encoder=None,
    policy=None,
):
    """Return unchanged text results plus an appearance/topology comparison."""
    selected_encoder = encoder or "clip-reid-frozen-cls-proj-v1"
    if policy is not None and encoder is not None:
        model_prefix = encoder.split(":", 1)[0]
        policy.check_model(model_prefix)
    floor = policy.min_score if policy is not None else None
    margin = policy.margin if policy is not None else None
    policy_id = policy.identity if policy is not None else None
    auto_link = policy.auto_link_enabled if policy is not None else True
    if not rows:
        return [], {
            "topology_revision": topology_revision,
            "topology_configured": bool(topology_edges),
            "encoder": selected_encoder,
            "policy_identity": policy_id,
            "auto_link_enabled": auto_link,
            "review_only": not auto_link,
            "suggested_links": 0,
            "candidate_pairs": [],
            "appearance_links": 0,
            "topology_links": 0,
            "changed_pairs": 0,
        }
    permanent_graph = None
    if topology_revision:
        permanent_graph, camera_index = _graph(
            camera_ids, topology_edges, permanent_only=True
        )
    else:
        camera_index = {camera: i for i, camera in enumerate(sorted(set(camera_ids)))}
    has_effective_periods = any(
        edge.get("effective_from") or edge.get("effective_to")
        for edge in topology_edges
    )
    tracks = []
    for row in rows:
        vector = row.get("appearance_vector")
        if vector is not None:
            vector = np.asarray(vector, dtype=np.float32)
            if (
                vector.ndim != 1
                or vector.shape[0] != 1280
                or not np.isfinite(vector).all()
            ):
                vector = None
            elif not np.isclose(np.linalg.norm(vector), 1, atol=1e-4):
                vector = None
        row["appearance_vector"] = vector
        start = row.get("track_start")
        end = row.get("track_end")
        timed = start is not None and end is not None
        view = View(
            camera_index[str(row["camera_id"])],
            start.timestamp() if timed else None,
            end.timestamp() if timed else None,
        )
        row_encoder = row.get("appearance_encoder")
        if row_encoder is not None and row_encoder != selected_encoder:
            raise ValueError("Mixed appearance encoders in association input")
        tracks.append(
            Segment(
                key=str(row["track_id"]),
                run=str(request_id),
                encoder=selected_encoder,
                view=view,
                vector=vector,
            )
        )

    count = len(tracks)
    baseline = np.full((count, count), -np.inf, dtype=np.float32)
    topology = np.full((count, count), -np.inf, dtype=np.float32)
    pairs = []
    for i in range(count):
        a = rows[i]
        av = tracks[i].vector
        if av is None:
            continue
        for j in range(i + 1, count):
            b = rows[j]
            bv = tracks[j].vector
            if bv is None or a["camera_id"] == b["camera_id"]:
                continue
            cosine = float(np.clip(av @ bv, -1, 1))
            base = (cosine + 1) / 2
            baseline[i, j] = baseline[j, i] = base
            if permanent_graph is None:
                continue
            first, second = (i, j)
            if tracks[first].view.start > tracks[second].view.start:
                first, second = second, first
            when_value = tracks[first].view.end
            reference_time = a.get("observed_at") or a["track_start"]
            when = datetime.fromtimestamp(when_value, tz=_time(reference_time).tzinfo)
            pair_graph = permanent_graph
            if has_effective_periods:
                pair_graph, _ = _graph(camera_ids, topology_edges, when=when)
            clocks_match = bool(
                a.get("clock_revision")
                and b.get("clock_revision")
                and a["clock_revision"] == b["clock_revision"]
            )
            detail = score(
                pair_graph,
                tracks[i].view,
                tracks[j].view,
                cosine,
                adjacency=True,
                timing=clocks_match,
            )
            reason = detail["reason"]
            adjusted = detail["score"]
            if adjusted is None and reason == "unknown_route":
                adjusted = base
                reason = "neutral_unknown_route"
            elif adjusted is None and reason == "missing_time":
                adjusted = base
            if adjusted is not None and isfinite(adjusted):
                topology[i, j] = topology[j, i] = adjusted
            pairs.append(
                {
                    "track_a": str(a["track_id"]),
                    "track_b": str(b["track_id"]),
                    "camera_a": a["camera"],
                    "camera_b": b["camera"],
                    "appearance_similarity": cosine,
                    "appearance_score": base,
                    "topology_score": adjusted,
                    "score_delta": (
                        float(adjusted - base) if adjusted is not None else None
                    ),
                    "reason": reason,
                    "timing_used": clocks_match and detail["time"] is not None,
                    "travel_prior": detail.get("time"),
                    "gap_seconds": detail.get("gap_s"),
                }
            )

    if auto_link:
        appearance_groups, _ = resolve(
            None, tracks, baseline, min_score=floor, margin=margin
        )
        topology_groups = (
            resolve(permanent_graph, tracks, topology, min_score=floor, margin=margin)[
                0
            ]
            if permanent_graph is not None
            else {}
        )
    else:
        # When automatic linking is disabled (experimental candidate policy),
        # keep every track in its own isolated group and emit review-only
        # confidence annotations on candidate pairs.
        appearance_groups = {
            t.key: f"{t.run}-r{idx + 1:06d}" for idx, t in enumerate(tracks)
        }
        topology_groups = dict(appearance_groups) if permanent_graph is not None else {}

    # Precompute runner-up cross-camera score per track for confidence margins.
    runner_up = {}
    if policy is not None:
        key_to_idx = {t.key: idx for idx, t in enumerate(tracks)}
        for pair in pairs:
            ta, tb = key_to_idx[pair["track_a"]], key_to_idx[pair["track_b"]]
            sa = pair["topology_score"]
            if sa is None or not isfinite(sa):
                sa = pair["appearance_score"]
            for t_i, other_i in ((ta, tb), (tb, ta)):
                cur = runner_up.get((t_i, other_i))
                if cur is None:
                    best_other = None
                    for k_j in range(count):
                        if k_j in (t_i, other_i):
                            continue
                        if tracks[k_j].view.camera == tracks[t_i].view.camera:
                            continue
                        cand = (
                            topology[t_i, k_j]
                            if permanent_graph is not None
                            and np.isfinite(topology[t_i, k_j])
                            else baseline[t_i, k_j]
                        )
                        if np.isfinite(cand):
                            if best_other is None or float(cand) > best_other:
                                best_other = float(cand)
                    runner_up[(t_i, other_i)] = best_other

    for row in rows:
        row["appearance_group"] = appearance_groups[str(row["track_id"])]
        if topology_groups:
            row["topology_group"] = topology_groups[str(row["track_id"])]
        row.pop("appearance_vector", None)
        row.pop("track_start", None)
        row.pop("track_end", None)
        row.pop("clock_revision", None)

    conflict_reasons = {
        "too_fast",
        "blocked_path",
        "non_overlapping",
        "travel_bounds",
        "overlap_conflict",
    }
    links = []
    suggested_links = 0
    key_to_idx = {t.key: idx for idx, t in enumerate(tracks)}
    for pair in pairs:
        entry = {
            **pair,
            "appearance_linked": (
                auto_link
                and appearance_groups[pair["track_a"]]
                == appearance_groups[pair["track_b"]]
            ),
            "topology_linked": (
                auto_link
                and topology_groups[pair["track_a"]] == topology_groups[pair["track_b"]]
            ),
        }
        if policy is not None:
            ta, tb = key_to_idx[pair["track_a"]], key_to_idx[pair["track_b"]]
            val = pair["topology_score"]
            if val is None or not isfinite(val):
                val = pair["appearance_score"]
            ru_a = runner_up.get((ta, tb))
            ru_b = runner_up.get((tb, ta))
            worst_ru = (
                max(ru_a, ru_b)
                if ru_a is not None and ru_b is not None
                else ru_a
                if ru_a is not None
                else ru_b
            )
            conf = classify_confidence(
                policy,
                float(val),
                runner_up_score=worst_ru,
                topology_conflict=pair["reason"] in conflict_reasons,
            )
            entry["confidence"] = conf
            if conf["tier"] in ("high", "medium") and conf["review_recommended"]:
                suggested_links += 1
        links.append(entry)

    return rows, {
        "topology_revision": topology_revision,
        "topology_configured": bool(topology_edges),
        "encoder": selected_encoder,
        "policy_identity": policy_id,
        "auto_link_enabled": auto_link,
        "review_only": not auto_link,
        "suggested_links": suggested_links,
        "candidate_pairs": sorted(
            links,
            key=lambda pair: (
                pair["topology_score"] is None,
                -(pair["topology_score"] or 0),
                pair["track_a"],
                pair["track_b"],
            ),
        )[:200],
        "appearance_links": sum(pair["appearance_linked"] for pair in links),
        "topology_links": sum(pair["topology_linked"] for pair in links),
        "changed_pairs": sum(
            pair["appearance_linked"] != pair["topology_linked"] for pair in links
        ),
    }
