"""Generate versioned tracklet descriptors from selected observations."""

from collections import defaultdict

import numpy as np

from app.reid.search import descriptor


def aggregate(observations, encoder, batch, dimension):
    if not observations:
        return [], np.empty((0, dimension), dtype=np.float32)
    matrix = encoder.encode([obs.path for obs in observations], batch_size=batch)
    if matrix.shape != (len(observations), dimension):
        raise ValueError("Encoder dimension mismatch")
    grouped = defaultdict(list)
    for obs, row in zip(observations, matrix, strict=True):
        grouped[obs.key].append(row)
    return list(grouped), np.stack([descriptor(rows) for rows in grouped.values()])
