"""Bounded, deterministic retrieval from independent archive feature spaces."""

import math

from fastapi import HTTPException

DEPTH = 768
RRF_K = 60


def checked_vector(response, dimensions):
    vector = response.get("vector")
    if (
        not isinstance(vector, list)
        or len(vector) != dimensions
        or any(type(x) not in (float, int) or not -1.001 <= x <= 1.001 for x in vector)
        or not math.isclose(math.hypot(*vector), 1, abs_tol=1e-4)
    ):
        raise HTTPException(
            502, "Worker returned an invalid or unnormalized query vector."
        )
    return vector


def ranking_info(mode):
    if mode == "combined":
        return {
            "ranking": "Equal-weight reciprocal rank fusion score",
            "ranking_version": "rrf-v1",
            "candidate_depth": DEPTH,
            "rrf_k": RRF_K,
        }
    return {
        "ranking": "cosine similarity; not a calibrated identity probability",
        "ranking_version": "appearance-cosine-v1"
        if mode == "image"
        else "semantic-cosine-v1",
    }


def fusion(visual, semantic, sort, limit):
    """Both lists are already scoped and ordered. Prefer the photo's crop on overlap."""
    by_track = {}
    for source, rows in (("image", visual), ("text", semantic)):
        seen = set()
        for row in rows:
            track = row["track_id"]
            if track in seen:
                continue
            seen.add(track)
            rank = len(seen)
            item = by_track.setdefault(track, dict(row, similarity=0.0, ranks={}))
            item["ranks"][source] = rank
            item["similarity"] += 1 / (RRF_K + rank)

    def key(item):
        when = item["observed_at"].timestamp()
        primary = when if sort == "earliest" else -when if sort == "latest" else 0
        return primary, -item["similarity"], when, item["track_id"]

    return sorted(by_track.values(), key=key)[:limit]
