"""Project detections onto calibrated SCOUT ground and compare synchronized views."""

import json
from collections import defaultdict
from itertools import combinations
from math import exp

import cv2
import numpy as np
from scipy.spatial import cKDTree

from app.pipeline.verify import lines
from app.topology.geometry import digest, ground

# At nominal 10 Hz, require distinct times within one frame and a robust median.
FRAME_US = 100_000
MIN_SUPPORT = 3


def locations(points, calibration, boxes):
    k, r, t, dist = (
        np.asarray(calibration[key], dtype=float) for key in ("K", "R", "T", "dist")
    )
    camera = points @ r.T + t.reshape(3)
    valid = (camera[:, 2] > 0.1) & (
        np.linalg.norm(camera[:, :2], axis=1) < 1.8 * camera[:, 2]
    )
    vertices = points[valid]
    pixels = cv2.projectPoints(vertices, r, t, k, dist)[0].reshape(-1, 2)
    x, y, right, bottom = np.asarray(boxes).T
    feet = np.column_stack(((x + right) / 2, bottom))
    residual, ids = cKDTree(pixels).query(feet)
    # A projected ground point must fall under the actual foot of the box.
    return vertices[ids, :2], residual <= (right - x) / 2


def evidence(samples):
    """One vote per distinct timestamp in each camera, even after clock stalls."""
    distances = defaultdict(list)
    used = defaultdict(set)
    for _, rows in sorted(samples.items()):
        for a, b in combinations(sorted(rows), 2):
            if a[1] == b[1] or abs(a[2] - b[2]) > FRAME_US:
                continue
            pair = (a[0], b[0])
            if (0, a[2]) in used[pair] or (1, b[2]) in used[pair]:
                continue
            used[pair].update(((0, a[2]), (1, b[2])))
            distances[pair].append(float(np.linalg.norm(a[3] - b[3])))
    return {
        pair: (len(ds), float(np.median(ds)))
        for pair, ds in distances.items()
        if len(ds) >= MIN_SUPPORT
    }


def project(root, run, graph):
    cfg = graph.graph["config"]
    files = graph.graph["files"]
    mesh = root / "meshes/mesh_ground_only.ply"
    if digest(mesh) != files[mesh.name]:
        raise ValueError("Ground mesh mismatch")
    points = ground(mesh, cfg["cell_m"])
    grouped = defaultdict(list)
    for track in lines(run / "tracklets.jsonl"):
        for obs in track["observations"]:
            box = obs["detection"]["box"]
            if (
                obs["timestamp_us"] is not None
                and 0 < box[3] < obs["height"]
                and (0 <= box[0] < box[2] <= obs["width"])
            ):
                grouped[track["camera"]].append(
                    (track["key"], obs["frame"], obs["timestamp_us"], box)
                )
    samples = defaultdict(list)
    for cam, rows in grouped.items():
        path = root / f"calibrations/cam_{cam}.json"
        if digest(path) != files[path.name]:
            raise ValueError("Camera calibration mismatch")
        xy, keep = locations(
            points, json.loads(path.read_bytes()), [r[3] for r in rows]
        )
        for (key, frame, time, _), p, valid in zip(rows, xy, keep, strict=True):
            if valid:
                samples[frame].append((key, cam, time, p))
    return evidence(samples)


def proximity(distance, tolerance):
    return exp(-0.5 * (distance / tolerance) ** 2)


def apply_ground(graph, a, b, measured, cosine, detail, floor):
    """Apply the spatial gate to a compatible pair and retain auditable evidence."""
    support, distance = measured
    if support < MIN_SUPPORT or not np.isfinite(distance) or distance < 0:
        raise ValueError("Invalid synchronized ground evidence")
    prior = proximity(distance, graph.graph["config"]["spatial_tolerance_m"])
    detail.update(support=support, distance_m=distance, proximity=prior)
    if (
        not graph.has_edge(a.camera, b.camera)
        or not graph[a.camera][b.camera]["overlap"]
    ):
        detail.update(score=None, reason="unconfirmed_overlap")
    elif cosine is not None and (detail["score"] is None or (cosine + 1) / 2 < floor):
        detail.update(score=None, reason="appearance_or_time_conflict")
    elif prior < floor:
        detail.update(score=None, reason="ground_conflict")
    else:
        detail.update(
            score=prior,
            reason="ground_and_appearance" if cosine is not None else "ground_only",
        )
        return True
    return False
