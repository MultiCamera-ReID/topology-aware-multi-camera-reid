"""Associate verified camera-local tracks without loading evaluation labels."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

import numpy as np
from app.association.resolve import Segment, associate, partition
from app.identity.history import histories
from app.pipeline.verify import lines, verify
from app.topology.geometry import digest
from app.topology.scoring import View
from app.topology.versions import check_run, decode


def load_graph(data):
    path = data / "topology/graph.json"
    return decode(json.loads(path.read_bytes()))


def inputs(run, graph=None, *, formal=False):
    m = json.loads((run / "manifest.json").read_bytes())
    args = m["args"]
    if args["dataset"] != "video" and (
        args["dataset"] != "scout"
        or args["sequence"] != 1
        or not 7800 <= args["start_frame"] < args["end_frame"] <= 9600
    ):
        raise ValueError("Outside SCOUT validation")
    checked = verify(run)
    if graph is not None:
        check_run(graph, m, checked["hashes"], formal=formal)
    elif args["dataset"] == "video":
        raise ValueError("Video graph required")
    with np.load(run / "descriptors.npz", allow_pickle=False) as data:
        vectors = dict(zip(data["keys"].tolist(), data["vectors"], strict=True))
    segments = []
    encoder = json.dumps(m["encoder"], sort_keys=True)
    for row in lines(run / "tracklets.jsonl"):
        times = [o["timestamp_us"] for o in row["observations"]]
        start, end = (
            (None, None) if None in times else (min(times) / 1e6, max(times) / 1e6)
        )
        segments.append(
            Segment(
                row["key"],
                args["run_id"],
                encoder,
                View(row["camera"], start, end),
                vectors.get(row["key"]),
            )
        )
    crops = defaultdict(list)
    for row in lines(run / "observations.jsonl"):
        crops[row["key"]].append(row)
    return segments, crops, checked["hashes"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, default=Path("artifacts/runs/phase51_full"))
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--formal", action="store_true")
    parser.add_argument(
        "--spatial-root", type=Path, help="Enable Phase 6.1 calibrated matching"
    )
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=False)
    graph = load_graph(args.data)
    segments, crops, hashes = inputs(args.run, graph, formal=args.formal)
    print("Verified", len(segments), "tracks", flush=True)
    pairs = None
    if args.spatial_root:
        from app.association.spatial import project

        pairs = project(args.spatial_root, args.run, graph)
        print("Synchronized pairs", len(pairs), flush=True)
    members, stats = associate(graph, segments, out, pairs)
    if pairs is not None:
        stats["spatial_pairs"] = len(pairs)
        missing = {s.key for s in segments if s.vector is None}
        extra = [pair for pair in sorted(pairs) if missing.intersection(pair)]
        (out / "extra_pairs.json").write_text(json.dumps(extra))
        stats["extra_sha256"] = digest(out / "extra_pairs.json")
    histories(out, segments, members["combined"], crops)
    stats.update(
        inputs=hashes,
        graph_sha256=digest(args.data / "topology/graph.json"),
        run=str(args.run),
        replay=False,
        formal=args.formal,
    )
    if args.replay:
        from tempfile import TemporaryDirectory

        random.Random(42).shuffle(segments)
        with TemporaryDirectory(dir=out) as tmp:
            again, _ = associate(graph, segments, Path(tmp), pairs)
            if any(partition(members[v]) != partition(again[v]) for v in members):
                raise ValueError("Unstable association")
        stats["replay"] = True
    (out / "association.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    main()
