"""Conservative link evidence from indexed tracks, independent of the active map."""

from collections import Counter, defaultdict
from dataclasses import dataclass

import networkx as nx
import numpy as np

from app.topology.evidence import RULES, shared, winners

BUCKET_SECONDS = 30


def connection_key(edge):
    source, target = str(edge["source_camera_id"]), str(edge["target_camera_id"])
    kind = edge["relationship"]
    if kind == "overlap":
        source, target = sorted((source, target))
    return f"{kind}:{source}:{target}"


def changes_since(previous, suggestions):
    before = {connection_key(edge): edge for edge in previous}
    after = {connection_key(edge): edge for edge in suggestions}
    return {
        "new": sorted(after.keys() - before.keys()),
        "updated": sorted(
            key for key in after.keys() & before.keys() if after[key] != before[key]
        ),
        "withdrawn": [before[key] for key in sorted(before.keys() - after.keys())],
    }


@dataclass
class Sample:
    key: str
    camera: str
    times: list[float]
    clock: str
    vector: np.ndarray
    evidence: dict


def camera_pair(left, right, clocks_verified):
    """Return unique mutual matches and suppress ambiguous or mistimed pairs."""
    metrics = Counter(comparisons=len(left) * len(right))
    events = []
    if not left or not right:
        return events, dict(metrics)
    sim = (
        np.stack([item.vector for item in left])
        @ np.stack([item.vector for item in right]).T
    )
    forward, reverse = winners(sim), winners(sim.T)
    metrics["ambiguous_or_weak"] = int(sum(forward < 0) + sum(reverse < 0))
    for index, other in enumerate(forward):
        if other < 0 or reverse[other] != index:
            continue
        a, b = left[index], right[other]
        metrics["mutual_matches"] += 1
        if (
            not clocks_verified
            or not a.clock
            or a.clock != b.clock
            or any(token in a.clock.casefold() for token in ("unverified", "unknown"))
        ):
            metrics["clock_skipped"] += 1
            continue
        if shared(a, b):
            kind, gap = "overlap", None
            a, b = sorted((a, b), key=lambda item: item.camera)
        else:
            a, b = sorted((a, b), key=lambda item: item.times[0])
            gap = b.times[0] - a.times[-1]
            if not 0 < gap <= RULES["max_gap_s"]:
                metrics["timing_skipped"] += 1
                continue
            kind = "transition"
        events.append(
            {
                "source": a.camera,
                "target": b.camera,
                "kind": kind,
                "a": a.key,
                "b": b.key,
                "start_a": a.times[0],
                "end_a": a.times[-1],
                "start_b": b.times[0],
                "end_b": b.times[-1],
                "gap": gap,
                "similarity": round(float(sim[index, other]), 5),
                "evidence": [a.evidence, b.evidence],
            }
        )
    return events, dict(metrics)


def summarize(events):
    """Suppress inconsistent match groups and keep one vote per time bucket."""
    graph = nx.Graph()
    for event in events:
        graph.add_node(
            event["a"], camera=event["source"], span=(event["start_a"], event["end_a"])
        )
        graph.add_node(
            event["b"], camera=event["target"], span=(event["start_b"], event["end_b"])
        )
        graph.add_edge(event["a"], event["b"], detail=event)

    votes = defaultdict(dict)
    for group in nx.connected_components(graph):
        if len({graph.nodes[key]["camera"] for key in group}) != len(group):
            continue
        for _, _, payload in graph.subgraph(group).edges(data=True):
            event = payload["detail"]
            if event["kind"] == "transition" and any(
                key not in (event["a"], event["b"])
                and event["end_a"] < graph.nodes[key]["span"][0]
                and graph.nodes[key]["span"][1] < event["start_b"]
                for key in group
            ):
                continue
            key = (event["source"], event["target"], event["kind"])
            bucket = int(event["start_b"] // BUCKET_SECONDS)
            previous = votes[key].get(bucket)
            if previous is None or event["similarity"] > previous["similarity"]:
                votes[key][bucket] = event

    suggestions, weak = [], 0
    for key, by_bucket in sorted(votes.items()):
        source, target, kind = key
        if len(by_bucket) < RULES["independent"]:
            weak += 1
            continue
        observations = sorted(by_bucket.values(), key=lambda row: row["start_b"])
        gaps = [row["gap"] for row in observations if row["gap"] is not None]
        bounds = np.percentile(gaps, [5, 50, 95]).round(6).tolist() if gaps else None
        examples = [
            {
                "sightings": row["evidence"],
                "gap": row["gap"],
                "similarity": row["similarity"],
            }
            for row in (
                observations[0],
                observations[len(observations) // 2],
                observations[-1],
            )
        ]
        suggestions.append(
            {
                "source_camera_id": source,
                "target_camera_id": target,
                "relationship": kind,
                "travel_seconds": bounds,
                "uncertainty": "high",
                "support": len(by_bucket),
                "examples": examples,
            }
        )
    return suggestions, weak
