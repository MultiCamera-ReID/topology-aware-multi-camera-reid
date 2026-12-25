"""Prepare a run snapshot or register a graph for a later video run."""

import argparse
import json
from pathlib import Path

import networkx as nx
from app.topology.evidence import from_run
from app.topology.versions import (
    CALIBRATED,
    MANUAL,
    STORE,
    UNKNOWN,
    registered,
    scoring_config,
    seal,
    validate,
)


def configured(spec):
    cameras = spec["cameras"]
    version = spec["version"]
    if version not in (MANUAL, CALIBRATED, UNKNOWN):
        raise ValueError("Expected manual, calibrated or unknown graph")
    graph = nx.DiGraph(
        version=version, config=scoring_config(cameras), cameras=sorted(cameras)
    )
    graph.add_nodes_from(cameras)
    if version == CALIBRATED:
        graph.graph["calibration_sha256"] = spec["calibration_sha256"]
    for item in spec["edges"]:
        attrs = dict(item)
        source, target = attrs.pop("source"), attrs.pop("target")
        if source not in graph or target not in graph or graph.has_edge(source, target):
            raise ValueError("Unknown camera or duplicate route")
        if set(attrs) - {"adjacent", "overlap", "seconds", "gap_m"}:
            raise ValueError("Unexpected route fields")
        graph.add_edge(source, target, **attrs)
    validate(seal(graph))
    return graph


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run", type=Path)
    mode.add_argument("--spec", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--graph-id")
    parser.add_argument("--development", action="store_true")
    args = parser.parse_args()
    if args.spec:
        if args.development or args.graph_id:
            parser.error("A specification cannot use learned or registered priors")
        graph = configured(json.loads(args.spec.read_bytes()))
    elif args.graph_id:
        if args.development:
            parser.error("Learn development priors from original tracking")
        graph = registered(args.graph_id)
    else:
        manifest = json.loads((args.run / "manifest.json").read_bytes())
        graph = from_run(
            args.run,
            scoring_config(manifest["args"]["cameras"]),
            development=args.development,
        )
    validate(graph)
    key = graph.graph["id"]
    if not args.output and not (args.development or args.spec):
        parser.error("Run-local graphs require --output")
    target = args.output or STORE / (key + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(
        nx.node_link_data(graph, edges="edges"), sort_keys=True, allow_nan=False
    )
    if not target.exists() or target.read_text() != data:
        with target.open("x") as file:
            file.write(data)
    print(key, graph.graph.get("state", graph.graph["version"]))


if __name__ == "__main__":
    main()
