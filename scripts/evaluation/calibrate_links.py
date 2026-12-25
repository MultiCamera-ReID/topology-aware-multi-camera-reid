"""Offline only. Fit development-view probabilities on disjoint SCOUT identities."""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path
from time import perf_counter

import numpy as np
from app.association.resolve import VARIANTS, Segment, link_barrier, resolve
from app.topology.geometry import digest
from app.topology.scoring import View, score
from app.topology.versions import SCOUT, version
from scipy.optimize import minimize
from scipy.special import expit
from scripts.evaluation.appearance import load, views
from scripts.processing.associate import load_graph


def split(labels):
    ordered = sorted(
        set(labels), key=lambda x: hashlib.sha256(f"step12-v1/{x}".encode()).digest()
    )
    return ordered[::2], ordered[1::2]


def metrics(truth, predicted):
    tp = int((truth & predicted).sum())
    fp = int((~truth & predicted).sum())
    fn = int((truth & ~predicted).sum())
    return dict(
        true_links=tp,
        false_merges=fp,
        missed_links=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
    )


def calibration(truth, p):
    error = 0.0
    for i in range(10):
        mask = np.minimum((p * 10).astype(int), 9) == i
        if mask.any():
            error += mask.mean() * abs(p[mask].mean() - truth[mask].mean())
    return dict(ece10=float(error), brier=float(np.mean((truth - p) ** 2)))


def fit(x, y):
    if len(np.unique(y)) != 2:
        raise ValueError("Both classes required")

    def loss(w):
        logits = x @ w
        return np.sum(np.logaddexp(0, logits) - y * logits) + 0.5 * (w[1:] @ w[1:])

    result = minimize(loss, np.zeros(x.shape[1]), method="L-BFGS-B")
    if not result.success:
        raise ValueError(result.message)
    return result.x


def examples(graph, tracks, labels):
    n = len(tracks)
    base = np.full((n, n), -np.inf)
    combined = base.copy()
    pairs = []
    for i, j in combinations(range(n), 2):
        a, b = tracks[i], tracks[j]
        if a.view.camera != b.view.camera:
            pairs.append((i, j))
    start = perf_counter()
    for i, j in pairs:
        cos = float(tracks[i].vector @ tracks[j].vector)
        base[i, j] = base[j, i] = (1 + np.clip(cos, -1, 1)) / 2
    appearance_order = np.argsort(-base, axis=1, kind="stable")
    appearance_ms = 1000 * (perf_counter() - start) / n
    start = perf_counter()
    allowed = []
    for i, j in pairs:
        a, b = tracks[i].view, tracks[j].view
        s = score(graph, a, b, base[i, j] * 2 - 1, **VARIANTS["combined"])["score"]
        if s is not None:
            combined[i, j] = combined[j, i] = s
        allowed.append(s is not None and link_barrier(graph, a, b) is None)
    map_order = np.argsort(-combined, axis=1, kind="stable")
    extra_ms = 1000 * (perf_counter() - start) / n
    i, j = np.array(pairs).T
    y = np.array([labels[a] == labels[b] for a, b in pairs])
    allowed = np.array(allowed)

    def hits(order, values):
        return {
            (i, int(j))
            for i, row in enumerate(order)
            for j in row[:10]
            if np.isfinite(values[i, j]) and labels[i] == labels[j]
        }

    initial = hits(appearance_order, base)
    revised = hits(map_order, combined)
    raw = base[i, j]
    x = np.column_stack(
        [
            np.ones(len(y)),
            10 * (raw - 0.8),
            10 * (np.where(allowed, combined[i, j], raw) - raw),
        ]
    )
    return (
        x,
        y,
        allowed,
        pairs,
        combined,
        dict(
            views=n,
            pairs=len(y),
            positives=int(y.sum()),
            lost_if_hard_filtered=int((y & ~np.isfinite(combined[i, j])).sum()),
            withheld_by_all_gates=int((y & ~allowed).sum()),
            pruned_from_search=0,
            appearance_top10_positives=len(initial),
            map_top10_positives=len(revised),
            dropped_from_top10=len(initial - revised),
            gained_in_top10=len(revised - initial),
            appearance_ms_per_view=appearance_ms,
            additional_map_ms_per_view=extra_ms,
        ),
    )


def evaluate(data):
    report = json.loads((data / "topology/report.json").read_bytes())
    graph = load_graph(data)
    if (
        version(graph) != SCOUT
        or graph.graph["id"] != report["graph"]
        or digest(data / "validation.npz") != report["cache_sha256"]
    ):
        raise ValueError("Expected matching frozen SCOUT inputs")
    dataset, vectors, _ = load(data)
    refs, matrix = views(dataset.query + dataset.gallery, vectors)
    labels = []
    tracks = []
    for i, (ref, row) in enumerate(zip(refs, report["observations"], strict=True)):
        if (Path(ref[0]).name, ref[1], ref[2]) != (
            row["crop"],
            row["label"],
            row["camera"],
        ):
            raise ValueError("Misaligned labels")
        labels.append(row["label"])
        tracks.append(
            Segment(
                str(i),
                "development",
                "frozen",
                View(row["camera"], row["start"], row["end"]),
                matrix[i],
            )
        )
    train, test = split(labels)

    def subset(ids):
        return [t for t, label in zip(tracks, labels, strict=True) if label in ids], [
            label for label in labels if label in ids
        ]

    x, y, ok, _, _, training = examples(graph, *subset(train))
    w = fit(x[ok], y[ok])
    held, truth = subset(test)
    x, y, ok, pairs, scores, testing = examples(graph, held, truth)
    probabilities = expit(x @ w)
    groups, _ = resolve(graph, held, scores, strict=True)
    linked = np.array([groups[held[i].key] == groups[held[j].key] for i, j in pairs])
    return dict(
        scope="SCOUT development views only",
        graph=report["graph"],
        cache=report["cache_sha256"],
        fit_ids=train,
        evaluation_ids=test,
        fit=training,
        evaluation=testing,
        coefficients=w.tolist(),
        eligible_pairs=int(ok.sum()),
        calibration=calibration(y[ok], probabilities[ok]),
        proposed_thresholds={
            str(t): metrics(y, ok & (probabilities >= t)) for t in [0.85, 0.90]
        },
        engineering_groups=metrics(y, linked),
        production_confidence=None,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(evaluate(args.data), indent=2, allow_nan=False)
    if args.output:
        args.output.write_text(result + "\n", encoding="utf8")
    print(result)
