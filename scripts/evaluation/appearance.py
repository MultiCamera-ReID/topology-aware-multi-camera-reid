"""Evaluate frozen appearance search on annotated SCOUT validation views."""

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
from app.datasets.scout import ScoutDevelopment
from app.reid.encoder import model_config
from app.reid.metrics import retrieval
from app.reid.search import AppearanceIndex, descriptor, unit


def load(data):
    dataset = ScoutDevelopment(data, validation_only=True)
    records = dataset.query + dataset.gallery
    with np.load(data / "validation.npz", allow_pickle=False) as cache:
        meta = json.loads(cache["metadata"].item())
        vectors = cache["vectors"]
        names = cache["names"].tolist()
    if (
        meta["model"] != model_config()
        or meta["manifest"]
        != hashlib.sha256((data / "development.csv").read_bytes()).hexdigest()
        or names != [Path(r[0]).name for r in records]
        or vectors.shape != (len(records), meta["model"]["embedding_dimension"])
    ):
        raise ValueError("Rebuild cache for current model and manifest")
    return dataset, unit(vectors), meta


def views(records, vectors):
    groups = defaultdict(list)
    for i, (_, pid, cam, _) in enumerate(records):
        groups[pid, cam].append(i)
    # Labels define reference tracklets only. The index gets opaque keys and cameras.
    refs = [records[indexes[0]] for indexes in groups.values()]
    matrix = np.stack([descriptor(vectors[indexes]) for indexes in groups.values()])
    return refs, matrix


def pair_scores(records, scores):
    pairs = {}
    for a in sorted({r[2] for r in records}):
        for b in sorted({r[2] for r in records} - {a}):
            gallery = [i for i, r in enumerate(records) if r[2] == b]
            available = {records[i][1] for i in gallery}
            queries = [
                i for i, r in enumerate(records) if r[2] == a and r[1] in available
            ]
            if queries:
                pairs[f"{a}->{b}"] = retrieval(
                    scores[np.ix_(queries, gallery)],
                    [records[i] for i in queries],
                    [records[i] for i in gallery],
                )
    return pairs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument("--query", type=int, default=0)
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--margin", type=float, default=0)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    data = args.data
    dataset, vectors, meta = load(data)
    nq = len(dataset.query)
    crop = retrieval(vectors[:nq] @ vectors[nq:].T, dataset.query, dataset.gallery)
    refs, matrix = views(dataset.query + dataset.gallery, vectors)
    scores = matrix @ matrix.T
    track = retrieval(scores, refs, refs)
    if refs != dataset.query:
        raise ValueError("Annotated views do not align with query order")
    single = retrieval(vectors[:nq] @ vectors[:nq].T, refs, refs)
    keys = [Path(r[0]).name for r in refs]
    if not 0 <= args.query < len(refs):
        parser.error(f"query must be between 0 and {len(refs)-1}")
    version = json.dumps(meta["model"], sort_keys=True)
    index = AppearanceIndex(keys, [r[2] for r in refs], matrix, version)
    truth = {k: r[1] for k, r in zip(keys, refs, strict=True)}
    results = []
    elapsed = []
    for key, ref, vector in zip(keys, refs, matrix, strict=True):
        t = time.perf_counter()
        result = index.search(
            vector,
            ref[2],
            version,
            k=args.top_k,
            threshold=args.threshold,
            margin=args.margin,
        )
        elapsed.append((time.perf_counter() - t) * 1000)
        for hit in result["hits"]:
            hit["correct"] = truth[hit["key"]] == ref[1]
        results.append(dict(query=key, camera=ref[2], **result))
    report = dict(
        metadata=meta,
        crops=crop,
        single_view_control=single,
        annotated_views=track,
        directed_pairs=pair_scores(refs, scores),
        median_search_ms=float(np.median(elapsed)),
        top1_errors=[i for i, r in enumerate(results) if not r["hits"][0]["correct"]],
        threshold=args.threshold,
        margin=args.margin,
        top_k=args.top_k,
        results=results,
    )
    filename = (
        "appearance.json"
        if (args.threshold, args.margin, args.top_k) == (None, 0, 5)
        else "search_trial.json"
    )
    (data / filename).write_text(json.dumps(report, indent=2))
    print(
        "Crops", crop, "Annotated views", track, "Median ms", report["median_search_ms"]
    )
    print(json.dumps(results[args.query], indent=2))


if __name__ == "__main__":
    main()
