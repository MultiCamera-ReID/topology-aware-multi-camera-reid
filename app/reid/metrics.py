"""Cross-camera retrieval metrics. Exclude all same-camera candidates."""

import numpy as np


def retrieval(scores, query, gallery):
    scores = np.asarray(scores)
    if scores.shape != (len(query), len(gallery)) or not np.isfinite(scores).all():
        raise ValueError("Invalid retrieval score matrix")
    if not query:
        raise ValueError("Empty query set")
    ranks = []
    aps = []
    for row, (_, pid, camera, _) in zip(scores, query, strict=True):
        order = np.argsort(-row, kind="stable")
        hits = [gallery[i][1] == pid for i in order if gallery[i][2] != camera]
        positions = np.flatnonzero(hits) + 1
        if not positions.size:
            raise ValueError("Query lacks a cross-camera positive")
        ranks.append(positions[0])
        aps.append(np.mean(np.arange(1, len(positions) + 1) / positions))
    result = {f"rank_{k}": float(np.mean(np.array(ranks) <= k)) for k in (1, 5, 10)}
    return dict(result, mAP=float(np.mean(aps)), queries=len(query))
