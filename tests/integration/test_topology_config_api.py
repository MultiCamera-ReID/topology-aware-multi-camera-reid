"""Site topology revisions against an isolated migrated database."""

import os

import pytest
from app.api.main import app
from app.storage.database import get_db_session, get_engine
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.getenv("RUN_DB_INTEGRATION") != "1", reason="Disposable DB"),
]


def test_publish_validate_history_and_reject_stale_revision():
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_database()")).startswith("m1_")

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "Topology QA", "timezone": "UTC"}
                ).json()
                other_site = client.post(
                    "/v2/sites", json={"name": "Other QA", "timezone": "UTC"}
                ).json()
                first = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "North"}
                ).json()
                second = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "South"}
                ).json()
                foreign = client.post(
                    f"/v2/sites/{other_site['id']}/cameras", json={"name": "Foreign"}
                ).json()
                url = f"/v2/sites/{site['id']}/topology"
                edge = {
                    "source_camera_id": first["id"],
                    "target_camera_id": second["id"],
                    "relationship": "transition",
                    "travel_seconds": [12, 25, 48],
                    "distance_m": 160,
                    "uncertainty": "medium",
                    "provenance": "operator-verified corridor",
                    "effective_from": "2026-01-01T00:00:00Z",
                }
                saved = client.post(url, json={"expected_revision": 0, "edges": [edge]})
                assert saved.status_code == 200, saved.text
                assert saved.json()["revision"] == 1
                loaded = client.get(url).json()
                assert loaded["revision"] == 1
                assert loaded["edges"][0]["travel_seconds"] == [12, 25, 48]
                assert loaded["validation"]["valid"] is True
                assert not loaded["validation"]["unconnected_camera_ids"]
                assert (
                    client.post(
                        url, json={"expected_revision": 0, "edges": []}
                    ).status_code
                    == 409
                )
                assert (
                    client.post(
                        url,
                        json={
                            "expected_revision": 1,
                            "edges": [dict(edge, target_camera_id=foreign["id"])],
                        },
                    ).status_code
                    == 422
                )
                assert (
                    client.post(
                        url,
                        json={"expected_revision": 1, "edges": [edge, edge]},
                    ).status_code
                    == 422
                )
                overlap = {
                    "source_camera_id": min(first["id"], second["id"]),
                    "target_camera_id": max(first["id"], second["id"]),
                    "relationship": "overlap",
                    "uncertainty": "low",
                    "provenance": "synchronized field check",
                }
                second_save = client.post(
                    url, json={"expected_revision": 1, "edges": [edge, overlap]}
                )
                assert second_save.status_code == 200, second_save.text
                assert second_save.json()["revision"] == 2
                history = client.get(url + "/history").json()
                assert [item["revision"] for item in history] == [2, 1]
                assert client.get(url).json()["revision"] == 2
        finally:
            app.dependency_overrides.pop(get_db_session)
