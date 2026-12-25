"""Shared graph contract for generation, association, replay and ingestion."""

import json
from math import isfinite
from pathlib import Path

import networkx as nx
import yaml

from app.reid.registry import SHA, fingerprint

ESTIMATED = "estimated-video-v1"
MANUAL = "manual-video-v1"
CALIBRATED = "calibrated-video-v1"
UNKNOWN = "uncalibrated-video-v1"
SCOUT = "scout-geometry-v1"
STORE = Path("artifacts/graphs")


def scoring_config(cameras):
    cfg = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "configs/topology.yaml").read_text()
    )
    return dict(
        cameras=sorted(cameras),
        **{
            k: cfg[k]
            for k in (
                "clock_tolerance_s",
                "generic_limit_s",
                "adjacency_weight",
                "timing_weight",
                "max_speed_mps",
                "spatial_tolerance_m",
            )
        },
    )


def version(graph):
    meta = graph.graph
    return meta.get("version", meta["config"].get("version"))


def identifier(graph):
    meta = {k: v for k, v in graph.graph.items() if k != "id"}
    if version(graph) in (UNKNOWN, SCOUT):
        return fingerprint(meta)
    return fingerprint(
        dict(
            meta=meta,
            nodes=sorted(graph.nodes(data=True)),
            edges=sorted(graph.edges(data=True)),
        )
    )


def seal(graph):
    graph.graph["id"] = identifier(graph)
    return graph


def numeric(x):
    return type(x) in (int, float) and isfinite(x) and x >= 0


def validate(graph):
    meta = graph.graph
    kind = version(graph)
    cfg = meta["config"]
    if (
        not graph.is_directed()
        or graph.is_multigraph()
        or not graph
        or any(type(c) is not int or not 0 <= c < 8 for c in graph)
        or meta.get("id") != identifier(graph)
    ):
        raise ValueError("Invalid camera graph or provenance mismatch")
    if kind == UNKNOWN:
        if graph.size() or sorted(graph) != meta.get("cameras"):
            raise ValueError("Unknown graph cannot assert routes")
        return
    if kind not in (SCOUT, ESTIMATED, MANUAL, CALIBRATED) or sorted(graph) != sorted(
        cfg["cameras"]
    ):
        raise ValueError("Unsupported graph version or camera set")
    if kind == SCOUT and not (meta.get("files") and meta.get("algorithm")):
        raise ValueError("SCOUT calibration provenance required")
    if kind == CALIBRATED and not SHA.fullmatch(meta.get("calibration_sha256", "")):
        raise ValueError("Calibration fingerprint required")
    if kind == ESTIMATED:
        source = meta["source"]
        if (
            meta["purpose"] not in ("development", "exploratory")
            or not source["run"]
            or not source["inputs"]
            or not SHA.fullmatch(source["encoder"])
            or meta["state"]
            != (
                "estimated"
                if graph.size()
                else "single_camera"
                if len(graph) == 1
                else "insufficient_evidence"
            )
        ):
            raise ValueError("Invalid estimate provenance")
    for field in (
        "clock_tolerance_s",
        "generic_limit_s",
        "adjacency_weight",
        "timing_weight",
        "spatial_tolerance_m",
        "max_speed_mps",
    ):
        if not numeric(cfg[field]):
            raise ValueError("Invalid topology settings")
    if cfg["max_speed_mps"] <= 0 or cfg["adjacency_weight"] + cfg["timing_weight"] > 1:
        raise ValueError("Invalid topology weights or speed")
    for a, b, e in graph.edges(data=True):
        if (
            "override" in e
            or a == b
            or not all(type(e[k]) is bool for k in ("overlap", "adjacent"))
        ):
            raise ValueError("Invalid directed link")
        bounds = e.get("seconds")
        if bounds is not None and (
            len(bounds) != 3
            or not all(map(numeric, bounds))
            or bounds != sorted(bounds)
        ):
            raise ValueError("Invalid timing quantiles")
        if kind in (SCOUT, CALIBRATED):
            if not numeric(e.get("gap_m")):
                raise ValueError("Calibrated distance required")
        elif "gap_m" in e:
            raise ValueError("Uncalibrated distance")
        if kind == ESTIMATED:
            count, shared = e["transitions"], e["simultaneous"]
            if (
                any(type(n) is not int or n < 0 for n in (count, shared))
                or max(count, shared) < 3
                or e["support"] != max(count, shared)
                or e["overlap"] != (shared >= 3)
                or (bounds is not None) != (count >= 3)
                or e["uncertainty"] not in ("high", "moderate")
                or any(sum(e[k].values()) != count for k in ("entry", "exit"))
            ):
                raise ValueError("Invalid transition evidence")


def decode(data):
    graph = nx.node_link_graph(data, edges="edges")
    if len(data["edges"]) != graph.size() or len(data["nodes"]) != len(graph):
        raise ValueError("Duplicate graph elements")
    validate(graph)
    return graph


def registered(graph_id):
    if not SHA.fullmatch(graph_id):
        raise ValueError("Invalid graph ID")
    data = json.loads((STORE / (graph_id + ".json")).read_bytes())
    graph = decode(data)
    if graph.graph["id"] != graph_id or version(graph) == SCOUT:
        raise ValueError("Wrong registered video graph")
    return graph


def check_run(graph, manifest, hashes, *, formal=False):
    """No evaluation of priors on their own source material."""
    args = manifest["args"]
    kind = version(graph)
    if args["dataset"] == "scout":
        if kind != SCOUT or not set(args["cameras"]) <= set(graph):
            raise ValueError("Expected SCOUT calibration")
        return
    if (
        args["dataset"] != "video"
        or kind == SCOUT
        or sorted(args["cameras"]) != sorted(graph)
    ):
        raise ValueError("Video graph does not match cameras")
    if kind != ESTIMATED:
        return
    source = graph.graph["source"]
    if graph.graph["purpose"] == "development":
        files = [
            v.get("sha256") or v.get("content_sha256")
            for v in manifest["inputs"].values()
        ]
        if (
            args["run_id"] == source["run"]
            or not files
            or not all(files)
            or len(source["files"]) != len(graph)
            or not all(SHA.fullmatch(x) for x in source["files"] + files)
            or set(files).intersection(source["files"])
            or source["inputs"]["tracklets.jsonl"] == hashes["tracklets.jsonl"]
        ):
            raise ValueError("Development and target footage must be disjoint")
    elif formal or args["run_id"] != source["run"]:
        raise ValueError("Same-recording estimates are exploratory only")
    else:
        original = manifest.get("reuse")
        if not original and source["encoder"] != fingerprint(manifest["encoder"]):
            raise ValueError("Wrong source encoder")
        for name, value in hashes.items():
            if original and name in ("descriptors.npz", "manifest.json"):
                continue
            if source["inputs"].get(name) != value:
                raise ValueError("Changed estimation inputs")
