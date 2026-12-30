import gzip
import json
from collections import Counter
from dataclasses import replace
from itertools import permutations

import networkx as nx
import numpy as np
import pytest
from app.association.resolve import Segment, associate, partition, resolve
from app.evaluation.identity import changes, match_frame, metrics
from app.identity.history import histories
from app.topology.scoring import View


@pytest.fixture
def graph():
    graph = nx.complete_graph(3, create_using=nx.DiGraph)
    graph.graph.update(
        id="test",
        config=dict(
            clock_tolerance_s=1,
            generic_limit_s=120,
            adjacency_weight=0.02,
            timing_weight=0.09,
            max_speed_mps=4,
            spatial_tolerance_m=3,
        ),
    )
    for _, _, edge in graph.edges(data=True):
        edge.update(adjacent=True, overlap=True, seconds=[1, 3, 7], gap_m=0)
    return graph


def track(key, cam, start=1, end=4):
    return Segment(key, "run", "v1", View(cam, start, end), np.array([1.0, 0.0]))


def test_replay_and_histories(graph, tmp_path):
    a, b, c = track("a", 0, 3, 8), track("b", 1), replace(track("c", 2), vector=None)
    for order in permutations([a, b, c]):
        result, stats = associate(graph, order, tmp_path)
        assert stats["without_descriptor"] == 1
        assert all(partition(m) == [["a", "b"], ["c"]] for m in result.values())
    histories(tmp_path, [a, b, c], result["combined"], {})
    first, last = map(
        json.loads, (tmp_path / "journeys.jsonl").read_text().splitlines()
    )
    assert [r["key"] for r in first["timeline"]] == ["b", "a"]
    assert first["links"][0]["components"]["source"] == 1
    assert last["timeline"][0]["status"] == "no_descriptor"
    assert last["confidence"] is None
    assert partition({"a": "x", "b": "x"}) == partition({"b": "y", "a": "y"})


@pytest.mark.parametrize("field", ["run", "encoder"])
def test_mixed(graph, tmp_path, field):
    with pytest.raises(ValueError):
        associate(
            graph, [track("a", 0), replace(track("b", 1), **{field: "bad"})], tmp_path
        )


def test_lookalikes_and_missing_clock(graph, tmp_path):
    a, b, c = track("a", 0), track("b", 1), track("c", 1)
    members, stats = associate(graph, [a, b, c], tmp_path)
    assert stats["actions"]["combined"]["ambiguous"] == 2
    assert len(partition(members["combined"])) == 3
    members, stats = associate(graph, [a, track("d", 1, None, None)], tmp_path)
    assert stats["combined_reasons"]["missing_time"] == 1
    assert len(partition(members["combined"])) == 2
    graph.remove_edge(0, 1)
    associate(graph, [a, b], tmp_path)
    with gzip.open(tmp_path / "decisions.jsonl.gz", "rt") as f:
        assert json.loads(next(f))["components"]["reason"] == "unknown_route"


def test_transitive_conflict_and_revisit(graph):
    tracks = [track("a", 0), track("b", 1), track("c", 2), track("d", 0)]
    matrix = np.full((4, 4), -np.inf)
    for i, j, value in [
        (0, 1, 0.99),
        (1, 2, 0.97),
        (2, 3, 0.96),
        (0, 2, 0.78),
        (1, 3, 0.79),
    ]:
        matrix[i, j] = matrix[j, i] = value
    members, decision = resolve(graph, tracks, matrix)
    assert decision(2, 3) == "component_conflict"
    assert members["a"] != members["d"]
    tracks[-1] = track("d", 0, 6, 9)
    assert len(partition(resolve(graph, tracks, matrix)[0])) == 1
    graph[0][2]["overlap"] = False
    members, decision = resolve(graph, tracks, matrix)
    assert members["a"] != members["c"]
    assert decision(1, 2) == "component_conflict"


def test_missed_and_extra_boxes():
    box = [0, 0, 10, 10]
    assert match_frame([(0, box)], []) == []
    assert len(match_frame([(0, box)], [("a", box), ("b", box)])) == 1
    cameras = {"a": 0, "b": 1}
    hits = {"a": Counter([0]), "b": Counter([0])}
    truth = {0: Counter([0]), 1: Counter([0, 0])}
    scores = metrics({"a": "x", "b": "x"}, cameras, {"a": 1, "b": 2}, hits, truth)
    assert scores["assignment_f1"] == pytest.approx(2 / 3)
    assert scores["precision"] == scores["recall"] == 0.5
    assert scores["pairs"]["0-1"]["expected"] == 2


def test_optimal_mapping_and_regressions():
    hits = {"a": Counter({0: 5, 1: 4}), "b": Counter({0: 4})}
    cameras = {"a": 0, "b": 1}
    members = {"a": "x", "b": "y"}
    scores = metrics(
        members, cameras, {"a": 9, "b": 4}, hits, {0: hits["a"], 1: hits["b"]}
    )
    assert scores["optimal_correct"] == 8
    assert scores["splits"] == scores["false_merges"] == 1
    assert scores["precision"] is None
    hits["a"] = Counter([1])
    assert changes(members, dict.fromkeys(members, "x"), cameras, hits)["regression"]


def test_private_review_cases():
    from app.evaluation.identity import review_cases

    cases = review_cases(
        dict(a="first", b="first", c="second"),
        dict(a=0, b=1, c=1),
        dict(a=Counter({10: 4}), b=Counter({12: 6}), c=Counter({10: 2})),
    )
    assert cases["false_link"] == [dict(a="a", b="b", support=4)]
    assert cases["missed_link"] == [dict(a="a", b="c", support=2)]


def test_synchronized_support():
    from app.association.spatial import evidence

    def frame(t, u):
        return [("a", 0, t, np.array([0.0, 0.0])), ("b", 1, u, np.array([1.0, 0.0]))]

    samples = {
        1: frame(0, 0),
        2: frame(0, 100000),
        3: frame(200000, 200000),
        4: frame(300000, 500000),
    }
    assert not evidence(samples)
    samples[5] = frame(600000, 600010)
    assert evidence(samples) == {("a", "b"): (3, 1.0)}


def test_spatial_matching_and_ambiguity(graph, tmp_path):
    a = track("a", 0, 1, 8)
    b = replace(track("b", 1, 1, 3), vector=None)
    c = replace(track("c", 1, 4, 7), vector=None)
    measured = {("a", "b"): (4, 0.2), ("a", "c"): (4, 0.2)}
    members, _ = associate(graph, [c, b, a], tmp_path, measured)
    assert len(partition(members["combined"])) == 1
    assert len(partition(members["represented"])) == 3
    assert len(partition(members["original"])) == 3
    c = replace(c, view=View(1, 2, 7))
    members, _ = associate(graph, [a, b, c], tmp_path, measured)
    assert len(partition(members["combined"])) == 3


def test_ground_rejections_and_original_control(graph, tmp_path):
    a, b = track("a", 0), track("b", 1)
    baseline, _ = associate(graph, [a, b], tmp_path)
    members, _ = associate(graph, [a, b], tmp_path, {("a", "b"): (5, 20.0)})
    assert members["original"] == baseline["combined"]
    assert len(partition(members["combined"])) == 2
    with pytest.raises(ValueError):
        associate(graph, [a, b], tmp_path, {("a", "b"): (1, 0.0)})
    b = replace(b, vector=-a.vector)
    members, _ = associate(graph, [a, b], tmp_path, {("a", "b"): (4, 0.0)})
    assert len(partition(members["combined"])) == 2


def test_filter_before_ranking(graph, tmp_path):
    a, b, c = track("a", 0), track("b", 1), track("c", 1, 5, 8)
    graph[0][1]["overlap"] = False
    graph[1][0]["overlap"] = False
    members, _ = associate(graph, [a, b, c], tmp_path, {})
    assert members["feasible"]["a"] == members["feasible"]["c"]
    assert members["feasible"]["a"] != members["feasible"]["b"]


def test_crop_diagnosis_and_fragmentation():
    from app.evaluation.association_diagnostics import crop_failure, diagnose

    short = dict(
        exclusion="no_eligible_crop",
        observations=[dict(detection=dict(box=[1, 2, 30, 31]), width=100, height=100)],
    )
    assert crop_failure(short, dict(min_width=16, min_height=48)) == "too_short"
    members = dict.fromkeys(
        ["original", "feasible", "represented", "combined"], {"a": "1", "b": "2"}
    )
    d = diagnose(
        members,
        dict(a=0, b=0),
        dict(a=2, b=1),
        dict(a=Counter([1, 2]), b=Counter([1])),
        {0: Counter([1, 1, 2])},
        dict(a="represented", b="too_short"),
        [],
    )
    assert d["fragmented_groups"] == d["minority_boxes"] == 1
    assert d["perfect_grouping_f1_bound"] == pytest.approx(2 / 3)


def test_ground_projection_rejects_unsupported_feet():
    from app.association.spatial import locations

    cal = dict(
        K=[[100, 0, 0], [0, 100, 0], [0, 0, 1]],
        R=np.eye(3),
        T=[0, 0, 10],
        dist=np.zeros(5),
    )
    xy, valid = locations(
        np.array([[1.0, 2.0, 0.0], [2.0, 1.0, -11.0]]),
        cal,
        [[8, 0, 12, 20], [90, 0, 94, 20]],
    )
    assert valid.tolist() == [True, False]
    assert xy[0].tolist() == [1, 2]


def test_spatial_history_without_descriptor(graph, tmp_path):
    a = track("a", 0)
    b = replace(track("b", 1), vector=None)
    members, _ = associate(graph, [a, b], tmp_path, {("a", "b"): (5, 0.3)})
    histories(tmp_path, [a, b], members["combined"], {})
    histories(tmp_path, [a, b], members["represented"], {}, variant="represented")
    journey = json.loads((tmp_path / "journeys.jsonl").read_text())
    assert journey["links"][0]["cosine"] is None
    assert journey["links"][0]["components"]["reason"] == "ground_only"
    assert len((tmp_path / "represented.jsonl").read_text().splitlines()) == 2
