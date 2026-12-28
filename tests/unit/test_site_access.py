"""Unit tests for explicit site classification and server-side access checks."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api import registry


class _FakeResult:
    def __init__(self, row):
        self._row = row

    def mappings(self):
        return self

    def one_or_none(self):
        return self._row


class _FakeDB:
    def __init__(self, row):
        self._row = row

    def execute(self, _sql, _params):
        return _FakeResult(self._row)


def test_test_sites_allowed_env(monkeypatch):
    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    assert registry.test_sites_allowed() is False
    for truthy in ("1", "true", "TRUE", "yes"):
        monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", truthy)
        assert registry.test_sites_allowed() is True
    monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "0")
    assert registry.test_sites_allowed() is False


def test_require_site_standard_allowed_in_operator_mode(monkeypatch):
    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    site_id = uuid4()
    registry.require_site(_FakeDB({"id": site_id, "site_kind": "standard"}), site_id)


@pytest.mark.parametrize("kind", ["demo", "qa"])
def test_require_site_blocks_demo_and_qa_in_operator_mode(monkeypatch, kind):
    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    site_id = uuid4()
    with pytest.raises(HTTPException) as exc:
        registry.require_site(_FakeDB({"id": site_id, "site_kind": kind}), site_id)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("kind", ["demo", "qa"])
def test_require_site_allows_demo_and_qa_in_admin_mode(monkeypatch, kind):
    monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "1")
    site_id = uuid4()
    registry.require_site(_FakeDB({"id": site_id, "site_kind": kind}), site_id)


def test_require_site_missing_returns_404(monkeypatch):
    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    with pytest.raises(HTTPException) as exc:
        registry.require_site(_FakeDB(None), uuid4())
    assert exc.value.status_code == 404


def test_site_name_does_not_affect_access(monkeypatch):
    """Access depends solely on explicit site_kind, never on site name."""
    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    site = SimpleNamespace(id=uuid4(), name="QA Demo Test Site", site_kind="standard")
    registry.require_site(_FakeDB({"id": site.id, "site_kind": site.site_kind}), site.id)
    with pytest.raises(HTTPException) as exc:
        registry.require_test_site_access("demo")
    assert exc.value.status_code == 403
