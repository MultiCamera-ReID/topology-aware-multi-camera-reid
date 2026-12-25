"""Isolated Phase 6 evaluator for annotated views and automatic tracks."""

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from app.association.resolve import Segment, associate, partition
from app.evaluation.association_diagnostics import crop_failure, diagnose
from app.evaluation.identity import changes, match_frame, metrics, review_cases
from app.pipeline.verify import lines
from app.topology.geometry import digest
from app.topology.versions import SCOUT, version
from scripts.evaluation.appearance import load, views
from scripts.evaluation.evaluate_tracking import ground_truth
from scripts.evaluation.topology import intervals
from scripts.processing.associate import load_graph


def evaluate(members, cameras, counts, hits, truth):
    results = {v: metrics(m, cameras, counts, hits, truth) for v, m in members.items()}
    differences = {
        v: changes(members["appearance"], members[v], cameras, hits)
        for v in ("timing", "combined")
    }
    return dict(
        metrics=results,
        changes=differences,
        review=review_cases(members["combined"], cameras, hits),
    )


def annotated(data, root, out):
    graph = load_graph(data)
    if version(graph) != SCOUT:
        raise ValueError("Annotated SCOUT evaluation requires SCOUT calibration")
    dataset, vectors, meta = load(data)
    refs, matrix = views(dataset.query + dataset.gallery, vectors)
    clock = root / "timestamps/timestamps_sequence_1.json"
    spans = intervals(graph, data, clock, refs)
    segments = []
    cameras = {}
    truth = defaultdict(Counter)
    hits = {}
    for i, (ref, vector, view) in enumerate(zip(refs, matrix, spans, strict=True)):
        key = f"view-{i:04d}"
        segments.append(
            Segment(key, "reference", json.dumps(meta["model"]), view, vector)
        )
        cameras[key] = view.camera
        truth[view.camera][ref[1]] += 1
        hits[key] = Counter([ref[1]])
    members, stats = associate(graph, segments, out)
    random.Random(42).shuffle(segments)
    with TemporaryDirectory(dir=out) as tmp:
        repeat, _ = associate(graph, segments, Path(tmp))
        if any(partition(members[v]) != partition(repeat[v]) for v in members):
            raise ValueError("Unstable reference assignment")
    return dict(
        association=stats,
        replay=True,
        cache=digest(data / "validation.npz"),
        clock=digest(clock),
        **evaluate(members, cameras, dict.fromkeys(cameras, 1), hits, truth),
    )


def automatic(folder, root):
    stats = json.loads((folder / "association.json").read_bytes())
    run = Path(stats["run"])
    for name, checksum in stats["inputs"].items():
        if digest(run / name) != checksum:
            raise ValueError("Changed run inputs")
    manifest = json.loads((run / "manifest.json").read_bytes())
    args = manifest["args"]
    start, end = args["start_frame"], args["end_frame"]
    if (
        args["dataset"] != "scout"
        or args["sequence"] != 1
        or not 7800 <= start < end <= 9600
    ):
        raise ValueError("Outside validation")
    members = json.loads((folder / "memberships.json").read_bytes())
    coverage = {}
    frames = defaultdict(list)
    cameras = {}
    counts = {}
    for row in lines(run / "tracklets.jsonl"):
        key = row["key"]
        cameras[key] = row["camera"]
        counts[key] = len(row["observations"])
        coverage[key] = crop_failure(row, manifest["config"]["selection"])
        for obs in row["observations"]:
            frames[row["camera"], obs["frame"]].append((key, obs["detection"]["box"]))
    hits = defaultdict(Counter)
    truth = defaultdict(Counter)
    labels = {}
    for cam in args["cameras"]:
        path = root / f"annotations/mot_format/sequence_1/cam_{cam}.txt"
        labels[cam] = digest(path)
        refs, _ = ground_truth(path, start, end)
        for i, boxes in enumerate(refs, start):
            truth[cam].update(pid for pid, _ in boxes)
            for key, pid in match_frame(boxes, frames[cam, i]):
                hits[key][pid] += 1
    return dict(
        labels=labels,
        diagnostics=(
            diagnose(
                members,
                cameras,
                counts,
                hits,
                truth,
                coverage,
                lines(folder / "journeys.jsonl"),
            )
            if "original" in members
            else None
        ),
        mixed=sum(len(hits[k]) > 1 for k in cameras),
        unmatched=sum(not hits[k] for k in cameras),
        **evaluate(members, cameras, counts, hits, truth),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument("--association", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=["annotated", "automatic"], required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = (
        annotated(args.data, args.root, args.output)
        if args.mode == "annotated"
        else automatic(args.association, args.root)
    )
    (args.output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False)
    )
    for name, row in report["metrics"].items():
        print(name, {k: v for k, v in row.items() if k != "pairs"})
