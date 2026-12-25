"""Audit persisted decisions and reconstruct memberships without reference labels."""

import argparse
import gzip
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx
from app.association.resolve import (
    LINK_POLICY,
    VARIANTS,
    incompatible,
    link_barrier,
    partition,
)
from app.pipeline.verify import lines
from app.topology.geometry import digest
from app.topology.scoring import View
from app.topology.versions import check_run
from scripts.processing.associate import load_graph


def audit(folder, data, variant="combined"):
    stats = json.loads((folder / "association.json").read_bytes())
    run = Path(stats["run"])
    graph = load_graph(data)
    check_run(
        graph,
        json.loads((run / "manifest.json").read_bytes()),
        stats["inputs"],
        formal=stats.get("formal", False),
    )
    if stats["graph"] != graph.graph["id"]:
        raise ValueError("Wrong graph version")
    if digest(data / "topology/graph.json") != stats["graph_sha256"]:
        raise ValueError("Graph changed")
    for name, checksum in stats["inputs"].items():
        if digest(run / name) != checksum:
            raise ValueError("Changed source files")
    members = json.loads((folder / "memberships.json").read_bytes())
    views = {}
    available = set()
    for t in lines(run / "tracklets.jsonl"):
        times = [o["timestamp_us"] for o in t["observations"]]
        span = (None, None) if None in times else (min(times) / 1e6, max(times) / 1e6)
        views[t["key"]] = View(t["camera"], *span)
        if not t["exclusion"]:
            available.add(t["key"])
    variants = list(VARIANTS)
    extra = set()
    if "spatial_pairs" in stats:
        variants.extend(["original", "feasible", "represented"])
        path = folder / "extra_pairs.json"
        if digest(path) != stats["extra_sha256"]:
            raise ValueError("Changed spatial pair list")
        extra = {tuple(pair) for pair in json.loads(path.read_bytes())}
        if any(
            a >= b
            or a not in views
            or b not in views
            or views[a].camera == views[b].camera
            or {a, b} <= available
            for a, b in extra
        ):
            raise ValueError("Invalid additional pair")
    if set(members) != set(variants):
        raise ValueError("Unexpected membership variants")
    expected = (
        (a, b)
        for a, b in combinations(sorted(views), 2)
        if views[a].camera != views[b].camera
        and ((a in available and b in available) or (a, b) in extra)
    )
    forests = {v: nx.Graph() for v in variants}
    counters = {v: Counter() for v in variants}
    for forest in forests.values():
        forest.add_nodes_from(views)
    links = {}
    count = 0
    with gzip.open(folder / "decisions.jsonl.gz", "rt") as f:
        for line in f:
            row = json.loads(line)
            a, b = row["a"], row["b"]
            if (a, b) != next(expected, None) or row["graph"] != stats["graph"]:
                raise ValueError("Missing, duplicate or invalid candidate")
            count += 1
            for v in variants:
                value, reason, action = row["variants"][v]
                if (
                    stats.get("link_policy") == LINK_POLICY
                    and v in ("combined", "represented")
                    and members[v][a] == members[v][b]
                    and (
                        value is None
                        or action == "ambiguous"
                        or value < stats["floor"]
                        or link_barrier(graph, views[a], views[b])
                    )
                ):
                    raise ValueError("Unsupported identity group")
                counters[v][action] += 1
                if action == "accepted":
                    if (a, b) in extra and (
                        v != "combined"
                        or reason != "ground_only"
                        or row["cosine"] is not None
                        or row["components"].get("support", 0) < 3
                    ):
                        raise ValueError("Unsupported descriptorless match")
                    if not reason or not stats["floor"] <= value <= 1.000001:
                        raise ValueError("Invalid accepted evidence")
                    forests[v].add_edge(a, b)
                    if v == variant:
                        links[a, b] = row
    if next(expected, None) or counters != stats["actions"]:
        raise ValueError("Decision totals differ")
    for v, forest in forests.items():
        groups = sorted(sorted(g) for g in nx.connected_components(forest))
        if groups != partition(members[v]) or (forest and not nx.is_forest(forest)):
            raise ValueError("Cannot reconstruct memberships")
        for group in groups:
            for a, b in combinations(group, 2):
                if incompatible(graph, views[a], views[b]):
                    raise ValueError("Incompatible journey")
    seen = {}
    crops = defaultdict(list)
    for crop in lines(run / "observations.jsonl"):
        crops[members[variant][crop["key"]]].append(crop)
    for journey in lines(
        folder / ("represented.jsonl" if variant == "represented" else "journeys.jsonl")
    ):
        gid = journey["identity"]
        if journey["crops"] != sorted(
            crops[gid],
            key=lambda c: (
                c["timestamp_us"] is None,
                c["timestamp_us"],
                c["key"],
                c["frame"],
            ),
        ):
            raise ValueError("Wrong journey crops")
        for entry in journey["timeline"]:
            key = entry["key"]
            if key in seen or views[key] != View(
                entry["camera"], entry["start"], entry["end"]
            ):
                raise ValueError("Invalid timeline")
            seen[key] = gid
        for row in journey["links"]:
            if (
                links.pop((row["a"], row["b"]), None) != row
                or members[variant][row["a"]] != gid
            ):
                raise ValueError("Unexpected link")
    if links or seen != members[variant]:
        raise ValueError("Journey coverage mismatch")
    return dict(
        candidates=count,
        tracks=len(seen),
        identities=len(set(seen.values())),
        variants=list(forests),
        replay=stats["replay"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument("--represented", action="store_true")
    args = parser.parse_args()
    report = audit(
        args.folder, args.data, "represented" if args.represented else "combined"
    )
    print(report)
    (
        args.folder
        / ("represented_verification.json" if args.represented else "verification.json")
    ).write_text(json.dumps(report, indent=2))
