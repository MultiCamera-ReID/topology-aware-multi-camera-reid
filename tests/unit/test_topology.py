from pathlib import Path

import networkx as nx
import numpy as np
import pytest
import yaml
from app.topology.geometry import footprint
from app.topology.scoring import View, score
from scripts.evaluation.topology import metrics


@pytest.fixture
def graph():
    graph = nx.DiGraph(config=yaml.safe_load(Path("configs/topology.yaml").read_text()))
    graph.add_edge(0, 1, adjacent=False, overlap=False, gap_m=40, seconds=[10, 25, 45])
    graph.add_edge(1, 2, adjacent=True, overlap=True, gap_m=0, seconds=[1, 5, 20])
    return graph


def test_projection_rejects_behind_camera_and_outside(graph):
    cal = dict(
        K=[[500, 0, 960], [0, 500, 540], [0, 0, 1]],
        R=[[1, 0, 0], [0, 0, -1], [0, 1, 0]],
        T=[0, 2, 0],
        dist=[0] * 5,
        view_id="test_0",
    )
    points = np.array([[0, 5, 0], [0, -5, 0], [200, 5, 0], [0, 100, 0]], dtype=float)
    node, visible = footprint(points, cal, graph.graph["config"])
    assert visible.tolist() == [0]
    assert node["center"] == [0, 0, 2]
    assert node["forward"] == [0, 1, 0]


def test_direction_and_speed(graph):
    a = View(0, 0, 1)
    b = View(1, 25, 26)
    match = score(graph, b, a, 0.6, timing=True)
    assert match["score"] > 0.8 and match["source"] == 0
    assert score(graph, a, View(1, 2, 3), 0.6, timing=True)["score"] is None
    reverse = score(graph, View(1, 0, 1), View(0, 2, 3), 0.6, timing=True)
    assert reverse["score"] == 0.8 and reverse["reason"] == "unknown_route"


def test_overlap_and_uncertainty(graph):
    a = View(1, 0, 2)
    for start in (1, 2.9):
        b = View(2, start, 4)
        result = score(graph, a, b, 0.8, timing=True, adjacency=True, generic=True)
        assert result["time"] == 1 and result["reason"] == "shared_visibility"
    assert score(graph, a, View(2, 130, 131), 0.8, generic=True)["score"] is None
    assert score(graph, a, View(2, 130, 131), 0.8, adjacency=True)["score"] is not None


def test_missing_time(graph):
    for t in (None, float("nan"), -1):
        result = score(graph, View(0, 0, t), View(1, 1, 2), 0.4, timing=True)
        assert result["score"] == 0.7 and result["reason"] == "missing_time"


def test_filter_recall_penalty():
    matrix = np.array([[-np.inf, 0.7, -np.inf], [-np.inf] * 3, [-np.inf] * 3])
    labels = np.array([1, 1, 1])
    cameras = np.arange(3)
    summary, top = metrics(matrix, labels, cameras)
    assert summary["lost"] == 5 and summary["positives"] == 6
    assert summary["rank_1"] == pytest.approx(1 / 3)
    assert summary["mAP"] == pytest.approx(1 / 6)
    assert top[1]["first"] is None
