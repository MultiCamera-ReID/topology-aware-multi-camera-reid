"""Synthetic appearance evidence only. No post-association identity labels."""

import json
import sys
from copy import deepcopy

import networkx as nx
import numpy as np
import pytest
from app.association.resolve import incompatible
from app.pipeline.verify import verify
from app.reid.registry import resolve
from app.topology.evidence import Track, estimate, from_run, shared
from app.topology.scoring import View, score
from app.topology.versions import (
    CALIBRATED,
    MANUAL,
    UNKNOWN,
    check_run,
    decode,
    scoring_config,
    validate,
)
from PIL import Image
from scripts.processing import associate, camera_graph
from scripts.processing.verify_association import audit


def synthetic(root):
    """Three independent 0 -> 1 crossings, simultaneous 1/2 and isolated 3."""
    cameras = list(range(4))
    encoder = resolve()
    manifest = dict(
        status="complete",
        args=dict(
            dataset="video",
            cameras=cameras,
            start_frame=0,
            end_frame=4,
            run_id="synthetic",
            sequence=1,
        ),
        encoder=encoder,
        inputs={},
        config=dict(selection=dict(max_samples=3)),
        cameras={},
    )
    tracks = []
    crops = []
    raw = []
    descriptors = []
    (root / "crops").mkdir(parents=True)
    for cam, base in enumerate([0, 6, 6, 15]):
        count = 3 if cam != 3 else 1
        manifest["inputs"][str(cam)] = dict(
            path=f"{cam}.mp4", offset_us=0, sha256=str(cam) * 64
        )
        manifest["cameras"][str(cam)] = dict(
            tracks=count, crops=count, detections=4 * count, excluded=0
        )
        detection = dict(box=[10, 10, 30, 75], confidence=0.95)
        obs = []
        for frame in range(4):
            time = int((base + frame * 0.25) * 1e6)
            raw.append(
                dict(
                    camera=cam,
                    frame=frame,
                    timestamp_us=time,
                    detections=[detection] * count,
                )
            )
            obs.append(
                dict(
                    frame=frame,
                    timestamp_us=time,
                    detection=detection,
                    width=100,
                    height=100,
                )
            )
        for i in range(count):
            key = f"synthetic-c{cam}-t{i}"
            tracks.append(
                dict(key=key, camera=cam, local_id=i, exclusion=None, observations=obs)
            )
            path = f"crops/{key}-0.png"
            Image.new("RGB", (20, 65)).save(root / path)
            crops.append(
                dict(
                    key=key,
                    camera=cam,
                    frame=0,
                    path=path,
                    quality=0.9,
                    timestamp_us=base * 1000000,
                    box=detection["box"],
                )
            )
            vector = np.zeros(1280, dtype=np.float32)
            vector[i if cam != 3 else 9] = 1
            descriptors.append(vector)
    for name, rows in [
        ("tracklets", tracks),
        ("observations", crops),
        ("detections", raw),
    ]:
        (root / (name + ".jsonl")).write_text(
            "".join(json.dumps(r) + "\n" for r in rows)
        )
    (root / "manifest.json").write_text(json.dumps(manifest))
    np.savez(
        root / "descriptors.npz",
        keys=[r["key"] for r in tracks],
        vectors=descriptors,
        model=json.dumps(encoder),
    )
    return manifest


def test_estimate_associate_replay(tmp_path, monkeypatch):
    run = tmp_path / "tracking"
    synthetic(run)
    data = tmp_path / "data"
    target = data / "topology/graph.json"
    monkeypatch.setattr(
        sys, "argv", ["camera_graph", "--run", str(run), "--output", str(target)]
    )
    camera_graph.main()
    graph = associate.load_graph(data)
    assert graph.graph["state"] == "estimated"
    assert graph[0][1]["seconds"] == [5.25] * 3
    assert graph[0][1]["transitions"] == 3
    assert graph[0][1]["exit"] == graph[0][1]["entry"] == {"lower-left": 3}
    assert not graph.has_edge(1, 0)
    assert graph[1][2]["overlap"] and graph[2][1]["simultaneous"] == 3
    assert graph[1][2]["seconds"] is None
    assert graph.degree(3) == 0
    assert not incompatible(graph, View(0, 0, 6), View(1, 0, 6))
    assert score(graph, View(0, 0, 1), View(1, 6.25, 7), 0.92, timing=True)["time"] == 1
    with pytest.raises(ValueError, match="exploratory"):
        associate.inputs(run, graph, formal=True)
    out = tmp_path / "association"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "associate",
            "--run",
            str(run),
            "--data",
            str(data),
            "--output",
            str(out),
            "--replay",
        ],
    )
    associate.main()
    assert audit(out, data)["tracks"] == 10
    changed = json.loads(target.read_text())
    changed["edges"][0]["seconds"] = [1, 2, 3]
    with pytest.raises(ValueError, match="provenance"):
        decode(changed)


def test_duplicate_sources_cannot_prove_overlap(tmp_path):
    manifest = synthetic(tmp_path)
    manifest["inputs"]["2"]["sha256"] = manifest["inputs"]["1"]["sha256"]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    graph = from_run(tmp_path, scoring_config(range(4)))
    assert graph.graph["source"]["duplicate_cameras"] == [1, 2]
    assert graph.graph["state"] == "insufficient_evidence"


def test_development_disjoint(tmp_path):
    manifest = synthetic(tmp_path)
    graph = from_run(tmp_path, scoring_config(range(4)), development=True)
    hashes = verify(tmp_path)["hashes"]
    with pytest.raises(ValueError, match="disjoint"):
        check_run(graph, manifest, hashes, formal=True)
    target = deepcopy(manifest)
    target["args"]["run_id"] = "validation"
    hashes["tracklets.jsonl"] = "e" * 64
    with pytest.raises(ValueError, match="disjoint"):
        check_run(graph, target, hashes, formal=True)
    for i, info in enumerate(target["inputs"].values()):
        info["sha256"] = str(i + 4) * 64
    check_run(graph, target, hashes, formal=True)


def test_sparse_ambiguous_and_nonconsecutive():
    def track(key, cam, times):
        return Track(
            key, cam, times, "middle-left", "middle-right", np.array([1.0, 0.0])
        )

    a = track("a", 0, [0, 1, 2])
    b = track("b", 1, [4, 5, 6])
    c = track("c", 2, [8, 9, 10])
    assert not shared(a, track("s", 1, [0, 0.5, 2]))
    assert estimate([a], [0], {}, {}).graph["state"] == "single_camera"
    ambiguous = estimate([a, b, track("duplicate", 1, b.times)], [0, 1], {}, {})
    assert not ambiguous.graph["weak"]
    sparse = estimate([a, b, c], [0, 1, 2], {}, {})
    assert sparse.graph["state"] == "insufficient_evidence"
    assert [(e["source"], e["target"]) for e in sparse.graph["weak"]] == [
        (0, 1),
        (1, 2),
    ]


def test_manual_calibrated_unknown_and_speed():
    link = dict(source=0, target=1, adjacent=True, overlap=False, seconds=[1, 2, 3])
    spec = dict(cameras=[0, 1], version=MANUAL, edges=[link])
    manual = camera_graph.configured(spec)
    a, b = View(0, 0, 1), View(1, 2, 3)
    assert score(manual, a, b, 0.95, timing=True)["score"] is not None
    link["gap_m"] = 100
    with pytest.raises(ValueError, match="distance"):
        camera_graph.configured(spec)
    calibrated = camera_graph.configured(
        dict(spec, version=CALIBRATED, calibration_sha256="a" * 64)
    )
    assert score(calibrated, a, b, 0.95, timing=True)["reason"] == "too_fast"
    unknown = camera_graph.configured(dict(spec, version=UNKNOWN, edges=[]))
    assert score(unknown, a, b, 0.95, timing=True)["reason"] == "unknown_route"
    for graph in (manual, calibrated, unknown):
        validate(decode(nx.node_link_data(graph, edges="edges")))
