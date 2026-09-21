"""Unit tests for the dependency-light backend health contract."""

import pytest

fastapi = pytest.importorskip("fastapi")

from app.api.main import health  # noqa: E402


def test_health_response() -> None:
    assert health() == {"status": "ok", "service": "backend"}
