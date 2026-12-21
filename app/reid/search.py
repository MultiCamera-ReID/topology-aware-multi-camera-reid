"""Appearance search independent of dataset labels or training code."""

import numpy as np


def unit(rows):
    rows = np.asarray(rows, dtype=np.float32)
    if rows.ndim != 2 or not rows.shape[1] or not np.isfinite(rows).all():
        raise ValueError("Expected a finite feature matrix")
    norms = np.linalg.norm(rows, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or (norms < 1e-8).any():
        raise ValueError("Degenerate embedding")
    return rows / norms


def descriptor(rows):
    observations = unit(rows)
    if not len(observations):
        raise ValueError("Empty tracklet")
    return unit(observations.mean(axis=0, keepdims=True))[0]


class AppearanceIndex:
    def __init__(self, keys, cameras, vectors, version):
        self.vectors = unit(vectors)
        if (
            len(set(keys)) != len(keys)
            or len(keys) != len(cameras)
            or len(keys) != len(self.vectors)
        ):
            raise ValueError("Inconsistent gallery")
        self.keys = list(keys)
        self.cameras = np.asarray(cameras)
        self.version = version

    def search(self, vector, camera, version, *, k=5, threshold=None, margin=0):
        if version != self.version:
            raise ValueError("Model mismatch")
        if (
            k < 1
            or not 0 <= margin <= 2
            or (threshold is not None and not -1 <= threshold <= 1)
        ):
            raise ValueError("Invalid search options")
        scores = np.clip(self.vectors @ unit([vector])[0], -1, 1)
        ids = sorted(
            np.flatnonzero(self.cameras != camera),
            key=lambda i: (-scores[i], self.keys[i]),
        )
        hits = [
            dict(
                key=self.keys[i], camera=self.cameras[i].item(), score=float(scores[i])
            )
            for i in ids[:k]
        ]
        if not ids:
            decision = "no_candidates"
        elif threshold is not None and hits[0]["score"] < threshold:
            decision = "below_threshold"
        elif len(ids) > 1 and scores[ids[0]] - scores[ids[1]] < margin:
            decision = "ambiguous"
        else:
            decision = "ranked" if threshold is None else "accepted"
        return dict(decision=decision, hits=hits)
