"""Pure request validation and interval arithmetic for on-demand plans."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from app.api.on_demand import PlanRequest
from app.storage.scheduler import _gaps, _merge
from pydantic import ValidationError


def test_feature_dependencies_and_camera_scope_are_validated():
    with pytest.raises(ValidationError):
        PlanRequest(
            camera_ids=[uuid4()],
            starts_at="2026-01-01T00:00:00Z",
            ends_at="2026-01-01T01:00:00Z",
            features={"appearance": "app-v1"},
        )
    with pytest.raises(ValidationError):
        PlanRequest(
            camera_ids=[uuid4(), uuid4()],
            starts_at="2026-01-01T00:00:00Z",
            ends_at="2026-02-02T00:00:00Z",
            features={"tracking": "track-v1"},
        )
    with pytest.raises(ValidationError):
        camera = uuid4()
        PlanRequest(
            camera_ids=[camera, camera],
            starts_at="2026-01-01T00:00:00Z",
            ends_at="2026-01-01T01:00:00Z",
            features={"tracking": "track-v1"},
        )


def test_coverage_intervals_merge_and_report_exact_gaps():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = datetime(2026, 1, 1, 1, tzinfo=UTC)
    intervals = [
        (start, start.replace(minute=10)),
        (start.replace(minute=8), start.replace(minute=20)),
        (start.replace(minute=30), start.replace(minute=40)),
    ]
    merged = _merge(intervals)
    assert merged == [
        (start, start.replace(minute=20)),
        (start.replace(minute=30), start.replace(minute=40)),
    ]
    assert _gaps(start, end, merged) == [
        (start.replace(minute=20), start.replace(minute=30)),
        (start.replace(minute=40), end),
    ]
