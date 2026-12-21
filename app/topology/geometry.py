"""Build the camera graph without reading observations or identity labels."""

import hashlib
import json
from itertools import combinations
from pathlib import Path

import cv2
import networkx as nx
import numpy as np
from plyfile import PlyData
from scipy.spatial import cKDTree


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def ground(path, cell):
    vertices = PlyData.read(str(path), known_list_len={"face": {"vertex_indices": 3}})[
        "vertex"
    ]
    xyz = np.column_stack([vertices[k] for k in "xyz"]).astype(float)
    if not np.isfinite(xyz).all():
        raise ValueError("Invalid ground coordinates")
    # One actual vertex per occupied XY cell to reduce mesh density bias.
    _, indices = np.unique(np.floor(xyz[:, :2] / cell), axis=0, return_index=True)
    return xyz[indices]


def footprint(points, cal, cfg):
    k, r, t, dist = (
        np.asarray(cal[key], dtype=float) for key in ("K", "R", "T", "dist")
    )
    t = t.reshape(3)
    if not np.allclose(r.T @ r, np.eye(3), atol=1e-5) or not np.isclose(
        np.linalg.det(r), 1
    ):
        raise ValueError("Invalid camera rotation")
    w, h = cfg["image_size"]

    def project(xyz):
        camera = xyz @ r.T + t
        # Exclude points behind the lens and extrapolation of radial distortion.
        valid = (camera[:, 2] > 0.1) & (
            np.linalg.norm(camera[:, :2], axis=1) < 1.8 * camera[:, 2]
        )
        uv = np.full((len(xyz), 2), np.nan)
        if valid.any():
            uv[valid] = cv2.projectPoints(xyz[valid], r, t, k, dist)[0].reshape(-1, 2)
        return uv, ((uv >= 0) & (uv < [w, h])).all(axis=1)

    feet, ok = project(points)
    head, visible = project(points + [0, 0, cfg["height_m"]])
    ids = np.flatnonzero(ok & visible & (feet[:, 1] - head[:, 1] >= cfg["min_pixels"]))
    return (
        dict(
            center=(-r.T @ t).tolist(),
            forward=r[2].tolist(),
            device=cal["view_id"].split("_")[0],
            cells=len(ids),
        ),
        ids,
    )


def build(root, cfg):
    mesh = root / "meshes/mesh_ground_only.ply"
    sources = {mesh.name: digest(mesh)}
    points = ground(mesh, cfg["cell_m"])
    graph = nx.DiGraph()
    masks = {}
    for cam in cfg["cameras"]:
        path = root / f"calibrations/cam_{cam}.json"
        sources[path.name] = digest(path)
        node, masks[cam] = footprint(points, json.loads(path.read_bytes()), cfg)
        graph.add_node(cam, **node)
    for a, b in combinations(sorted(graph), 2):
        left, right = masks[a], masks[b]
        if min(len(left), len(right)) < cfg["minimum_cells"]:
            continue
        shared = len(np.intersect1d(left, right))
        overlap = shared >= cfg["shared_cells"]
        x, y = points[left], points[right]
        gap = float(cKDTree(x).query(y)[0].min())
        rng = np.random.default_rng([cfg["seed"], a, b])
        distances = np.linalg.norm(rng.choice(x, 4096) - rng.choice(y, 4096), axis=1)
        times = distances / rng.choice(cfg["speeds_mps"], 4096)
        attrs = dict(
            shared=shared,
            overlap=overlap,
            gap_m=gap,
            adjacent=overlap or gap <= cfg["adjacent_gap_m"],
            seconds=np.percentile(times, [5, 50, 95]).tolist(),
        )
        # No one-way restrictions are known. Keep both directions explicit.
        graph.add_edge(a, b, **attrs)
        graph.add_edge(b, a, **attrs)
    provenance = dict(config=cfg, files=sources, algorithm=digest(Path(__file__)))
    graph.graph.update(provenance)
    graph.graph["id"] = hashlib.sha256(
        json.dumps(provenance, sort_keys=True).encode()
    ).hexdigest()
    return graph, {cam: points[ids, :2] for cam, ids in masks.items()}
