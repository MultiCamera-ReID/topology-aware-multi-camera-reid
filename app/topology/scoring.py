"""Explainable soft scoring and conservative filters for camera pairs."""

from dataclasses import dataclass
from math import exp, isfinite


@dataclass(frozen=True)
class View:
    camera: int
    start: float | None
    end: float | None

    @property
    def timed(self):
        return (
            self.start is not None
            and self.end is not None
            and isfinite(self.start)
            and isfinite(self.end)
            and self.start <= self.end
        )


def score(graph, a, b, cosine, *, generic=False, adjacency=False, timing=False):
    cfg = graph.graph["config"]
    if a.camera == b.camera or not isfinite(cosine):
        raise ValueError("Expected a finite cross-camera score")
    base = (max(-1.0, min(1.0, cosine)) + 1) / 2
    result = dict(
        score=base,
        reason="appearance",
        adjacency=None,
        time=None,
        source=None,
        target=None,
        gap_s=None,
        delta_s=None,
    )
    if not (generic or adjacency or timing):
        return result
    if not a.timed or not b.timed:
        return dict(result, reason="missing_time")
    a, b = sorted((a, b), key=lambda v: (v.start + v.end, v.camera))
    gap = max(0.0, b.start - a.end)
    delta = ((b.start - a.start) + (b.end - a.end)) / 2
    result.update(source=a.camera, target=b.camera, gap_s=gap, delta_s=delta)
    tol = cfg["clock_tolerance_s"]
    if not graph.has_edge(a.camera, b.camera) and (adjacency or timing):
        return dict(result, reason="unknown_route")
    if generic and gap > cfg["generic_limit_s"] + tol:
        return dict(result, score=None, reason="generic_window")
    if not (adjacency or timing):
        return dict(result, reason="inside_window")
    edge = graph[a.camera][b.camera]
    value = base
    if adjacency:
        adj = float(edge["adjacent"])
        result["adjacency"] = adj
        value += cfg["adjacency_weight"] * (adj - base)
    if timing:
        # Span overlap alone does not prove simultaneous sightings in sparse samples.
        if gap <= tol and edge["overlap"]:
            prior = 1.0
            reason = "shared_visibility"
        else:
            minimum = (
                max(0.0, edge["gap_m"] - cfg["spatial_tolerance_m"])
                / cfg["max_speed_mps"]
            )
            if delta + tol < minimum:
                return dict(result, score=None, reason="too_fast")
            low, mid, high = edge["seconds"]
            width = max(tol, (mid - low if delta < mid else high - mid) / 1.645, 1.0)
            prior = exp(-0.5 * (max(0.0, abs(delta - mid) - tol) / width) ** 2)
            reason = "travel_prior"
        value += cfg["timing_weight"] * (prior - base)
        result["time"] = prior
    else:
        reason = "adjacency"
    return dict(result, score=value, reason=reason)
