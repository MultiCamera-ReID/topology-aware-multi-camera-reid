"""Run all predeclared variants over the same frozen validation views."""

import argparse
import csv
import gzip
import json
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
import yaml
from app.topology.geometry import build, digest
from app.topology.scoring import View, score
from scripts.evaluation.appearance import load, views

VARIANTS = {
    "appearance": {},
    "generic": dict(generic=True),
    "adjacency": dict(adjacency=True),
    "timing": dict(timing=True),
    "combined": dict(generic=True, adjacency=True, timing=True),
}


def intervals(graph, data, timestamps, refs):
    clock = json.loads(timestamps.read_bytes())
    samples = defaultdict(list)
    with (data / "development.csv").open() as f:
        for row in csv.DictReader(f):
            if row["split"] != "validation":
                continue
            cam = int(row["camera"])
            device = graph.nodes[cam]["device"]
            samples[int(row["pid"]), cam].append(
                clock.get(row["frame"], {}).get(device)
            )
    result = []
    for _, pid, cam, _ in refs:
        times = samples[pid, cam]
        if not times or any(t is None or not np.isfinite(t) for t in times):
            result.append(View(cam, None, None))
        else:
            result.append(View(cam, min(times), max(times)))
    return result


def metrics(matrix, labels, cameras, source=None, target=None):
    """Count filtered positives as misses, including fully rejected queries."""
    ranks = []
    aps = []
    positives = lost = total = removed = 0
    top = []
    for i, row in enumerate(matrix):
        if source is not None and cameras[i] != source:
            continue
        possible = cameras != cameras[i]
        if target is not None:
            possible &= cameras == target
        truth = (labels == labels[i]) & possible
        keep = possible & np.isfinite(row)
        total += int(possible.sum())
        removed += int((possible & ~keep).sum())
        count = int(truth.sum())
        if not count:
            continue
        positives += count
        lost += int((truth & ~keep).sum())
        order = np.argsort(-row, kind="stable")
        order = order[keep[order]]
        pos = np.flatnonzero(truth[order]) + 1
        ranks.append(int(pos[0]) if len(pos) else np.inf)
        aps.append(float((np.arange(1, len(pos) + 1) / pos).sum() / count))
        top.append(
            dict(
                query=i,
                first=int(order[0]) if len(order) else None,
                hits=order[:5].tolist(),
                correct=ranks[-1] == 1,
            )
        )
    summary = dict(
        queries=len(ranks),
        candidates=total,
        removed=removed,
        positives=positives,
        lost=lost,
    )
    if ranks:
        summary.update(
            mAP=float(np.mean(aps)),
            **{f"rank_{k}": float(np.mean(np.asarray(ranks) <= k)) for k in (1, 5, 10)},
        )
    return summary, top


def evaluate(graph, observations, similarities, labels, out):
    cfg = graph.graph["config"]
    cameras = np.array([v.camera for v in observations])
    matrices = {key: np.full(similarities.shape, -np.inf) for key in VARIANTS}
    reasons = defaultdict(Counter)
    with gzip.open(out / "decisions.jsonl.gz", "wt", encoding="utf8") as f:
        for i, a in enumerate(observations):
            for j, b in enumerate(observations):
                if a.camera == b.camera:
                    continue
                cosine = float(similarities[i, j])
                row = dict(i=i, j=j, cosine=cosine, graph=graph.graph["id"])
                for key, options in VARIANTS.items():
                    detail = score(graph, a, b, cosine, **options)
                    row[key] = detail
                    reasons[key][detail["reason"]] += 1
                    if detail["score"] is not None:
                        matrices[key][i, j] = detail["score"]
                f.write(json.dumps(row, allow_nan=False) + "\n")
    variants = {}
    for key, matrix in matrices.items():
        summary, top = metrics(matrix, labels, cameras)
        pairs = {
            f"{a}->{b}": metrics(matrix, labels, cameras, a, b)[0]
            for a in cfg["cameras"]
            for b in cfg["cameras"]
            if a != b
        }
        variants[key] = dict(
            summary=summary, top=top, pairs=pairs, reasons=dict(reasons[key])
        )
        print(key, summary, flush=True)
    return variants


def observed(observations, labels, cfg):
    # Retrospective diagnostics only. Never passed to graph building or scoring.
    totals = Counter()
    times = defaultdict(list)
    for pid in np.unique(labels):
        seq = sorted(
            [v for i, v in enumerate(observations) if labels[i] == pid and v.timed],
            key=lambda v: (v.start, v.camera),
        )
        for a, b in zip(seq, seq[1:], strict=False):
            if b.start - a.end > cfg["clock_tolerance_s"]:
                totals[a.camera] += 1
                times[a.camera, b.camera].append(b.start - a.end)
    return {
        f"{a}->{b}": dict(
            n=len(t),
            fraction=len(t) / totals[a],
            gap_quantiles_s=np.percentile(t, [5, 50, 95]).tolist(),
        )
        for (a, b), t in times.items()
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    args = parser.parse_args()
    data = args.data
    out = data / "topology"
    out.mkdir(exist_ok=True)
    cfg = yaml.safe_load(Path("configs/topology.yaml").read_text())
    graph, footprints = build(args.root, cfg)
    (out / "graph.json").write_text(
        json.dumps(nx.node_link_data(graph, edges="edges"), indent=2)
    )
    dataset, vectors, meta = load(data)
    refs, matrix = views(dataset.query + dataset.gallery, vectors)
    clock = args.root / "timestamps/timestamps_sequence_1.json"
    obs = intervals(graph, data, clock, refs)
    labels = np.array([r[1] for r in refs])
    variants = evaluate(graph, obs, matrix @ matrix.T, labels, out)
    baseline = json.loads((data / "appearance.json").read_text())["annotated_views"]
    for metric, value in baseline.items():
        if not np.isclose(variants["appearance"]["summary"][metric], value):
            raise ValueError(f"Baseline mismatch: {metric}")
    report = dict(
        graph=graph.graph["id"],
        metadata=meta,
        clock_sha256=digest(clock),
        scorer_sha256=digest(
            Path(__file__).resolve().parents[2] / "app/topology/scoring.py"
        ),
        evaluator_sha256=digest(Path(__file__)),
        cache_sha256=digest(data / "validation.npz"),
        variants=variants,
        observed=observed(obs, labels, cfg),
        observations=[
            dict(**vars(v), crop=Path(r[0]).name, label=r[1])
            for v, r in zip(obs, refs, strict=True)
        ],
    )
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    (out / "footprints.json").write_text(
        json.dumps({k: v.round(2).tolist() for k, v in footprints.items()})
    )


if __name__ == "__main__":
    main()
