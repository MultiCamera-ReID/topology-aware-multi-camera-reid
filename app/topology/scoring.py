"""Explainable soft scoring and conservative filters for camera pairs."""

from dataclasses import dataclass
from math import exp, isfinite

from app.topology.versions import CALIBRATED, ESTIMATED, SCOUT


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
    override = (
        graph.get_edge_data(a.camera, b.camera, {}).get("override")
        if adjacency or timing
        else None
    )
    if override:
        if override["kind"] == "blocked":
            return dict(result, score=None, reason="blocked_path")
        if override["kind"] != "overlap" and a.end > b.start + tol:
            return dict(result, score=None, reason="non_overlapping")
        if timing and not (override["kind"] == "overlap" and gap <= tol):
            if (
                override["distance"] is not None
                and gap + tol < override["distance"] / override["speed"]
            ):
                return dict(result, score=None, reason="too_fast")
            if gap + tol < override["minimum"] or gap - tol > override["maximum"]:
                return dict(result, score=None, reason="travel_bounds")
    estimated = graph.graph.get("version") == ESTIMATED and not override
    if (
        generic
        and gap > cfg["generic_limit_s"] + tol
        and not ((estimated or override) and timing)
    ):
        return dict(result, score=None, reason="generic_window")
    if not (adjacency or timing):
        return dict(result, reason="inside_window")
    edge = graph[a.camera][b.camera]
    if estimated and not edge["overlap"] and a.end > b.start + tol:
        return dict(result, reason="unknown_overlap")
    if estimated and not edge.get("seconds") and gap > tol:
        return dict(result, reason="unknown_travel_time")
    uncertainty = edge.get("uncertainty", "low")
    weight = (
        0.25
        if uncertainty == "high"
        else 0.5
        if estimated or uncertainty == "medium"
        else 1
    )
    value = base
    if adjacency:
        adj = float(edge["adjacent"])
        result["adjacency"] = adj
        result["adjacency_delta"] = weight * cfg["adjacency_weight"] * (adj - base)
        value += result["adjacency_delta"]
    if timing:
        # Span overlap alone does not prove simultaneous sightings in sparse samples.
        if gap <= tol and edge["overlap"]:
            prior = 1.0
            reason = "shared_visibility"
        else:
            if (
                not override
                and graph.graph.get("version", cfg.get("version"))
                in (SCOUT, CALIBRATED)
                and edge.get("gap_m") is not None
            ):
                minimum = (
                    max(0.0, edge["gap_m"] - cfg["spatial_tolerance_m"])
                    / cfg["max_speed_mps"]
                )
                if delta + tol < minimum:
                    return dict(result, score=None, reason="too_fast")
            if not edge.get("seconds"):
                return dict(result, score=value, reason="unknown_travel_time")
            low, mid, high = edge["seconds"]
            elapsed = (
                delta
                if not override and graph.graph.get("version", SCOUT) == SCOUT
                else gap
            )
            width = max(tol, (mid - low if elapsed < mid else high - mid) / 1.645, 1.0)
            prior = exp(-0.5 * (max(0.0, abs(elapsed - mid) - tol) / width) ** 2)
            reason = "travel_prior"
        result["timing_delta"] = weight * cfg["timing_weight"] * (prior - base)
        value += result["timing_delta"]
        result["time"] = prior
    else:
        reason = "adjacency"
    return dict(result, score=value, reason=reason)
