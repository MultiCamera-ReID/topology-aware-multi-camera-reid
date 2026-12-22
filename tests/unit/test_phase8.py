"""Recorded preview invariants."""

import pytest
from app.ui.replay import colour, label, overlay
from PIL import Image


def test_overlay_scales_and_preserves_source(tmp_path):
    path = tmp_path / "frame.png"
    Image.new("RGB", (200, 100)).save(path)
    identity = "example-g000021"
    item = dict(
        track="example-c2-t7",
        identity=identity,
        width=400,
        height=200,
        detection={"box": [20, 80, 120, 180]},
    )
    assert overlay(path, [item]).getpixel((10, 40)) == colour(identity)
    assert overlay(path, []).getpixel((10, 40)) == (0, 0, 0)
    assert label(item["track"]) == "T7"
    assert label(identity) == "G000021"
    assert colour(identity) != colour("example-g000022")


def test_missing_preview(tmp_path):
    with pytest.raises(OSError):
        overlay(tmp_path / "absent.jpg", [])
