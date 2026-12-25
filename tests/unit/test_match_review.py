import gzip
import json

import numpy as np
import pytest
from app.api.match_review import compare
from app.association.resolve import Segment, associate, resolve
from app.topology.revisions import Revision, overlay
from app.topology.scoring import View
from app.topology.versions import UNKNOWN
from scripts.evaluation.calibrate_links import calibration, fit, metrics, split
from scripts.processing.camera_graph import configured


def fixture():
    graph = configured(dict(version=UNKNOWN, cameras=[0, 1, 2], edges=[]))
    positions = {i: (0.1, 0.1) for i in graph}
    revision = Revision(
        positions=positions,
        routes=[
            dict(source=0, target=1, kind="blocked", minimum=0, maximum=10, speed=2),
            dict(source=0, target=2, kind="link", minimum=2, maximum=10, speed=2),
        ],
    )
    edited = overlay(graph, revision.snapshot("run", graph.graph["id"], list(graph)))
    tracks = [
        Segment(
            str(i), "run", "encoder", View(i, i * 3, i * 3 + 1), np.array([1.0, 0.0])
        )
        for i in graph
    ]
    return graph, edited, tracks


def test_lookalikes_are_searchable_but_separate(tmp_path):
    graph, edited, tracks = fixture()
    for source in (graph, edited):
        memberships, _ = associate(source, tracks, tmp_path)
        ids = memberships["combined"]
        assert ids["0"] != ids["1"]
        with gzip.open(tmp_path / "decisions.jsonl.gz", "rt") as stream:
            rows = [d for d in map(json.loads, stream) if d["a"] == "0"]
        ranked = compare(source, "0", {t.key: t.view for t in tracks}, rows, ids)
        assert {r["track"] for r in ranked} == {"1", "2"}
        assert all(r["confidence"] is None for r in ranked)
        if source is graph:
            assert all(r["barrier"] == "unknown_route" for r in ranked)
            assert len(set(ids.values())) == 3
        else:
            best, blocked = ranked
            assert blocked["appearance_rank"] == 1 and blocked["combined_rank"] == 2
            assert blocked["barrier"] == "blocked_path" and blocked["combined"] is None
            assert best["same_group"]
            c = best["components"]
            assert best["combined"] == pytest.approx(
                best["appearance"] + c["timing_delta"] + c["adjacency_delta"]
            )


def test_no_transitive_bridge():
    graph, _, tracks = fixture()
    for a, b in [(0, 1), (1, 2), (0, 2)]:
        graph.add_edge(a, b, adjacent=True, overlap=False, seconds=[1, 3, 9])
    matrix = np.array(
        [[-np.inf, 0.99, 0.6], [0.99, -np.inf, 0.98], [0.6, 0.98, -np.inf]]
    )
    groups, decision = resolve(graph, tracks, matrix, strict=True)
    assert groups["0"] != groups["2"]
    assert decision(1, 2) == "component_conflict"


def test_probability_experiment():
    a, b = split([4, 2, 2, 5, 7])
    assert not set(a) & set(b) and set(a + b) == {2, 4, 5, 7}
    y = np.array([True, False])
    assert calibration(y, np.array([0.9, 0.1]))["ece10"] == pytest.approx(0.1)
    assert metrics(y, ~y)["false_merges"] == metrics(y, ~y)["missed_links"] == 1
    assert metrics(y, np.zeros(2, bool))["precision"] is None
    with pytest.raises(ValueError):
        fit(np.ones((2, 2)), np.ones(2))


def test_ambiguous_pair_cannot_be_merged_through_a_third_camera():
    graph, _, tracks = fixture()
    tracks.append(Segment("3", "run", "encoder", View(2, 6, 7), np.array([1.0, 0.0])))
    for a, b in [(0, 1), (1, 2), (0, 2)]:
        graph.add_edge(a, b, adjacent=True, overlap=False, seconds=[1, 3, 9])
    matrix = np.full((4, 4), -np.inf)
    for a, b, v in [(0, 1, 0.99), (1, 2, 0.97), (0, 2, 0.92), (0, 3, 0.919)]:
        matrix[a, b] = matrix[b, a] = v
    trace = {}
    groups, decision = resolve(graph, tracks, matrix, strict=True, trace=trace)
    assert decision(0, 2) == "ambiguous"
    assert groups["0"] != groups["2"]
    assert trace["attempts"]["1"]["2"] == "component_conflict"
    assert trace["ambiguous"]["0"] == [2]
