from types import SimpleNamespace

import pytest
from app.topology.revisions import Revision, Route, overlay, review
from app.topology.scoring import View, score
from app.topology.versions import UNKNOWN
from scripts.processing.camera_graph import configured


def revision(**edits):
    graph = configured(dict(version=UNKNOWN, cameras=[0, 1], edges=[]))
    route = dict(source=0, target=1, kind="link", minimum=2, maximum=10, speed=2)
    draft = Revision(
        positions={0: (0.1, 0.2), 1: (0.3, 0.4)}, routes=[Route(**(route | edits))]
    )
    return graph, draft


def test_layout_and_revert():
    graph, draft = revision()

    def snapshot():
        return draft.snapshot("run", graph.graph["id"], [0, 1])

    a = snapshot()
    draft.positions[0] = (0.5, 0.5)
    draft.plan = "a" * 64
    draft.width_m = 110
    b = snapshot()
    assert a["id"] != b["id"] and a["scoring"] == b["scoring"]
    x, y = View(0, 0, 1), View(1, 7, 9)

    def value(s):
        return score(overlay(graph, s), x, y, 0.95, adjacency=True, timing=True)

    assert value(a) == value(b)
    draft.routes = []
    assert snapshot()["scoring"] == graph.graph["id"]
    assert value(snapshot()) == score(graph, x, y, 0.95, adjacency=True, timing=True)
    assert not graph.edges


def test_directional_limits():
    def reason(start, reverse=False, **changes):
        g, d = revision(**changes)
        edited = overlay(g, d.snapshot("run", g.graph["id"], [0, 1]))
        return score(
            edited,
            View(int(reverse), 0, 1),
            View(int(not reverse), start, start + 2),
            0.9,
            timing=True,
        )["reason"]

    assert reason(7, kind="blocked") == "blocked_path"
    assert reason(7, True, kind="blocked") == "unknown_route"
    assert reason(1, kind="overlap") == "shared_visibility"
    assert reason(20) == "travel_bounds"
    assert reason(4, distance=18, confirmed=True) == "too_fast"
    with pytest.raises(ValueError):
        revision(distance=10)
    with pytest.raises(ValueError):
        revision(maximum=1)


def test_review_saved_descriptors():
    g, d = revision(kind="blocked")
    rows = [
        SimpleNamespace(
            key=str(i),
            camera=i,
            identity="one",
            embedding=[1, 0],
            start_us=i * 6000000,
            end_us=i * 6000000 + 1000000,
        )
        for i in range(2)
    ]
    edited = overlay(g, d.snapshot("run", g.graph["id"], [0, 1]))
    assert review(g, rows, "r", "m")["changed"] == []
    result = review(edited, rows, "r", "m")
    assert result["changed"] == ["0", "1"] and result["revised"] == 2
    assert result["reasons"] == {"blocked_path": 1}
    assert review(g, rows, "r", "m")["changed"] == []
