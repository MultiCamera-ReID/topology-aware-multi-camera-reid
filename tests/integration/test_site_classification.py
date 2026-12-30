"""Integration test for explicit site classification and server-side access checks."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.main import app
from app.storage.database import get_db_session, get_engine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable DB"),
]


def test_site_classification_filters_list_and_blocks_direct_api(monkeypatch):
    with get_engine().connect() as conn:
        db_name = conn.scalar(text("SELECT current_database()"))
        assert db_name.startswith(("m1_", "r10", "test_", "reid_test")), db_name

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "1")
                std = client.post(
                    "/v2/sites",
                    json={"name": "QA-looking Standard Site", "timezone": "UTC", "site_kind": "standard"},
                )
                assert std.status_code == 201, std.text
                demo = client.post(
                    "/v2/sites",
                    json={"name": "Building A", "timezone": "UTC", "site_kind": "demo"},
                )
                assert demo.status_code == 201, demo.text
                qa = client.post(
                    "/v2/sites",
                    json={"name": "Building B", "timezone": "UTC", "site_kind": "qa"},
                )
                assert qa.status_code == 201, qa.text

                # Admin mode sees all three and explicit classification
                admin_list = client.get("/v2/sites")
                assert admin_list.status_code == 200
                assert admin_list.headers["X-Site-Access-Mode"] == "admin"
                admin_ids = {row["id"] for row in admin_list.json()}
                assert {std.json()["id"], demo.json()["id"], qa.json()["id"]}.issubset(admin_ids)

                # Operator mode hides demo/qa regardless of site name
                monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "0")
                op_list = client.get("/v2/sites")
                assert op_list.status_code == 200
                assert op_list.headers["X-Site-Access-Mode"] == "operator"
                op_ids = {row["id"] for row in op_list.json()}
                assert std.json()["id"] in op_ids
                assert demo.json()["id"] not in op_ids
                assert qa.json()["id"] not in op_ids

                # Direct API calls to demo/qa fail with 403 across sub-routes
                for restricted in (demo.json()["id"], qa.json()["id"]):
                    for path in (
                        f"/v2/sites/{restricted}",
                        f"/v2/sites/{restricted}/archive",
                        f"/v2/sites/{restricted}/topology",
                        f"/v2/sites/{restricted}/investigations",
                        f"/v2/sites/{restricted}/indexing-schedules/workspace",
                        f"/v2/sites/{restricted}/cache",
                    ):
                        resp = client.get(path)
                        assert resp.status_code == 403, f"{path} -> {resp.status_code}: {resp.text}"

                # Standard site named "QA-looking..." stays accessible
                assert client.get(f"/v2/sites/{std.json()['id']}").status_code == 200

                # Operator cannot create or reclassify a site as demo/qa
                assert client.post(
                    "/v2/sites",
                    json={"name": "Nope", "timezone": "UTC", "site_kind": "qa"},
                ).status_code == 403
                assert client.put(
                    f"/v2/sites/{std.json()['id']}",
                    json={"site_kind": "demo"},
                ).status_code == 403
        finally:
            app.dependency_overrides.clear()


def test_operator_mode_blocks_mutating_routes_and_preserves_default_standard(monkeypatch):
    with get_engine().connect() as conn:
        db_name = conn.scalar(text("SELECT current_database()"))
        assert db_name.startswith(("m1_", "r10", "test_", "reid_test")), db_name

        # Legacy-style insert without site_kind defaults to 'standard'
        default_row = (
            conn.execute(
                text(
                    "INSERT INTO archive_sites (name, timezone) "
                    "VALUES ('Demo QA Legacy Row', 'UTC') RETURNING id, site_kind"
                )
            )
            .mappings()
            .one()
        )
        assert default_row["site_kind"] == "standard"
        conn.commit()

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "1")
                hidden = client.post(
                    "/v2/sites",
                    json={"name": "Production North Wing", "timezone": "UTC", "site_kind": "demo"},
                )
                assert hidden.status_code == 201, hidden.text
                hidden_id = hidden.json()["id"]

                monkeypatch.setenv("ARCHIVE_ALLOW_TEST_SITES", "0")
                assert client.get(f"/v2/sites/{default_row['id']}").status_code == 200
                for method, path, body in (
                    ("POST", f"/v2/sites/{hidden_id}/search-plans", {"prompt": "person in blue"}),
                    ("POST", f"/v2/sites/{hidden_id}/cache/cleanup", {"review_key": "invalid"}),
                    ("PUT", f"/v2/sites/{hidden_id}/topology/draft", {"expected_version": 0, "base_revision": 0, "edges": [], "layout": {}}),
                    ("POST", f"/v2/sites/{hidden_id}/indexing-schedules/preview", {"timezone": "UTC", "camera_ids": [], "start": "2026-12-25T12:00:00", "end": None}),
                ):
                    resp = client.request(method, path, json=body)
                    assert resp.status_code == 403, f"{method} {path} -> {resp.status_code}: {resp.text}"
        finally:
            app.dependency_overrides.clear()
            conn.rollback()
            conn.execute(text("DELETE FROM archive_sites WHERE name IN ('Demo QA Legacy Row', 'Production North Wing')"))
            conn.commit()
