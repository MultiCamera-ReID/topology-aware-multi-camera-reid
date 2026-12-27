"""Input validation for site topology revisions."""

from uuid import UUID

import pytest
from app.api.topology_config import Edge
from pydantic import ValidationError

CAMERA_A = UUID("00000000-0000-0000-0000-000000000001")
CAMERA_B = UUID("00000000-0000-0000-0000-000000000002")


def test_transition_allows_unknown_time_and_rejects_unordered_bounds():
    edge = Edge(
        source_camera_id=CAMERA_A,
        target_camera_id=CAMERA_B,
        relationship="transition",
    )
    assert edge.travel_seconds is None
    with pytest.raises(ValidationError):
        Edge(
            source_camera_id=CAMERA_A,
            target_camera_id=CAMERA_B,
            relationship="transition",
            travel_seconds=(20, 10, 30),
        )


def test_overlap_is_symmetric_and_has_no_travel_bounds():
    edge = Edge(
        source_camera_id=CAMERA_A,
        target_camera_id=CAMERA_B,
        relationship="overlap",
    )
    assert edge.relationship == "overlap"
    with pytest.raises(ValidationError):
        Edge(
            source_camera_id=CAMERA_B,
            target_camera_id=CAMERA_A,
            relationship="overlap",
        )
    with pytest.raises(ValidationError):
        Edge(
            source_camera_id=CAMERA_A,
            target_camera_id=CAMERA_B,
            relationship="overlap",
            travel_seconds=(1, 2, 3),
        )


def test_no_self_links_or_timezone_free_effective_ranges():
    with pytest.raises(ValidationError):
        Edge(
            source_camera_id=CAMERA_A,
            target_camera_id=CAMERA_A,
            relationship="transition",
            travel_seconds=(1, 2, 3),
        )
    with pytest.raises(ValidationError):
        Edge(
            source_camera_id=CAMERA_A,
            target_camera_id=CAMERA_B,
            relationship="transition",
            travel_seconds=(1, 2, 3),
            effective_from="2026-01-01T00:00:00",
        )
