"""Unit tests for explicit site classification and server-side access checks."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.api import registry
from fastapi import HTTPException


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


def test_operator_blocks_all_v2_site_routes(monkeypatch):
    from app.api import main as api_main
    from app.storage.database import get_db_session
    from fastapi.testclient import TestClient

    monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "0")
    test_site = "11111111-1111-1111-1111-111111111111"
    other_id = "22222222-2222-2222-2222-222222222222"

    class _RestrictedSiteSession:
        def execute(self, statement, params=None):
            sql = str(statement)

            class _Res:
                def mappings(self):
                    return self

                def one_or_none(self):
                    if "FROM archive_sites" in sql:
                        return {"id": test_site, "site_kind": "demo"}
                    raise AssertionError(f"Handler SQL executed before site check: {sql}")

            return _Res()

        def scalar(self, statement, params=None):
            raise AssertionError(f"Handler scalar executed before site check: {statement}")

        def commit(self):
            return None

        def rollback(self):
            return None

        def close(self):
            return None

    def _override_db():
        yield _RestrictedSiteSession()

    api_main.app.dependency_overrides[get_db_session] = _override_db
    try:
        client = TestClient(api_main.app)
        paths = []
        for path, ops in api_main.app.openapi()["paths"].items():
            if path.startswith("/v2/sites/{site}"):
                for method in sorted(ops):
                    if method.upper() == "OPTIONS":
                        continue
                    resolved = (
                        path.replace("{site}", test_site)
                        .replace("{revision}", "1" if "revisions" in path else other_id)
                        .replace("{source}", other_id)
                        .replace("{camera}", other_id)
                        .replace("{schedule}", other_id)
                        .replace("{plan}", other_id)
                        .replace("{request}", other_id)
                        .replace("{journey}", other_id)
                        .replace("{media}", other_id)
                        .replace("{run}", other_id)
                        .replace("{action}", "pause")
                        .replace("{channel}", "0")
                        .replace("{location}", other_id)
                        .replace("{binding}", other_id)
                    )
                    paths.append((method.upper(), resolved))
        assert len(paths) >= 85, f"Expected all /v2/sites/{{site}} routes, got {len(paths)}"
        for method, url in paths:
            response = client.request(method, url)
            assert response.status_code == 403, f"{method} {url} returned {response.status_code}: {response.text}"
    finally:
        api_main.app.dependency_overrides.clear()


def test_on_demand_routes_import_and_enforce_require_site(monkeypatch):
    from app.api import on_demand
    from fastapi import HTTPException

    monkeypatch.delenv("ARCHIVE_ALLOW_TEST_SITES", raising=False)
    site_id, plan_id, req_id = uuid4(), uuid4(), uuid4()
    with pytest.raises(HTTPException) as exc_submit:
        on_demand.submit_plan(site_id, plan_id, _FakeDB({"id": site_id, "site_kind": "demo"}), "key-1")
    assert exc_submit.value.status_code == 403

    with pytest.raises(HTTPException) as exc_cancel:
        on_demand._set_subscriber_state(site_id, req_id, _FakeDB({"id": site_id, "site_kind": "qa"}), "cancelled")
    assert exc_cancel.value.status_code == 403
