from app.api.archive_journey import _visible_map


def test_published_network_is_filtered_without_modifying_the_snapshot():
    snapshot = {
        "revision": 3,
        "layout": {key: {"x": i, "y": 2} for i, key in enumerate("ABC")},
        "cameras": {key: {"name": key} for key in "ABCD"},
        "edges": [
            {"source_camera_id": a, "target_camera_id": b}
            for a, b in ("AB", "BA", "BC")
        ],
    }
    result = _visible_map(snapshot, ["A", "B", "D"])
    assert set(result["layout"]) == {"A", "B"}
    assert set(result["cameras"]) == {"A", "B", "D"}
    assert result["edges"] == snapshot["edges"][:2]
    assert _visible_map(snapshot, None) == snapshot
    assert len(snapshot["edges"]) == 3
    assert _visible_map(snapshot, [])["cameras"] == {}
    assert _visible_map(None, None) is None
