"""Registry API against an isolated migrated database."""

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


def test_registration_and_replay(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_database()")).startswith("m1_")

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                    exercise(client, conn, str(tmp_path))
        finally:
            app.dependency_overrides.pop(get_db_session)


def exercise(client, conn, archive_root):
    def create(path, **body):
        response = client.post(path, json=body)
        assert response.status_code in (200, 201), response.text
        return response.json()

    root = "/v2/sites"
    assert (
        client.post(root, json=dict(name="A", timezone="Bogus/Zone")).status_code == 422
    )
    site = create(root, name="Building", timezone="Asia/Kolkata")["id"]
    other = create(root, name="Annex", timezone="UTC")["id"]
    base = f"{root}/{site}"
    assert (
        client.put(base, json={"name": "Building Two", "timezone": "UTC"}).status_code
        == 200
    )
    assert client.put(base, json={"timezone": "Bogus/Zone"}).status_code == 422
    floor = create(base + "/locations", name="Ground")
    room = create(base + "/locations", name="Hall", parent_id=floor["id"])
    assert (
        client.put(
            base + "/locations/" + floor["id"],
            json={"name": "Ground", "parent_id": room["id"]},
        ).status_code
        == 422
    )
    foreign = create(f"{root}/{other}/locations", name="Other")
    source = create(
        base + "/sources",
        adapter="local-folder",
        settings={
            "root": archive_root,
            "channel_paths": {"1": "CAM01"},
            "api_token": "redact",
        },
    )
    snapshot = client.get(base).json()
    assert "secret_ref" not in source and "secret_ref" not in snapshot["sources"][0]
    assert "api_token" not in str(client.get(base).json()["sources"])
    changed = client.put(
        base + "/sources/" + source["id"],
        json={
            "adapter": "recorder-api",
            "secret_ref": "vault://pilot/key",
            "settings": {"host": "nvr.local"},
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["secret_configured"] is True
    assert "vault://" not in changed.text
    source = changed.json()
    assert (
        client.put(base + "/sources/" + source["id"], json={"secret_ref": None}).json()[
            "secret_configured"
        ]
        is False
    )
    assert (
        client.post(
            base + "/cameras", json=dict(name="X", location_id=foreign["id"])
        ).status_code
        == 422
    )
    for i in range(8):
        camera = create(base + "/cameras", name=f"Camera {i}", location_id=room["id"])
        url = base + "/cameras/" + camera["id"]
        binding = dict(
            source_id=source["id"], channel=str(i), starts_at="2026-01-01T00:00:00Z"
        )
        channel = create(url + "/bindings", **binding)
        assert client.post(url + "/bindings", json=binding).status_code == 409
        ref = dict(
            binding_id=channel["id"],
            external_key=f"clip{i}",
            fingerprint=f"{i:064x}",
            starts_at="2026-01-02T10:12:00Z",
            ends_at="2026-01-02T10:37:00Z",
            clock_revision="manual",
        )
        first = create(base + "/recordings", **ref)
        assert create(base + "/recordings", **ref) == first
        assert (
            client.post(
                base + "/recordings", json=dict(ref, ends_at="2026-01-02T10:38:00Z")
            ).status_code
            == 409
        )
        assert (
            client.put(url, json=dict(name="Renamed", location_id=floor["id"])).json()[
                "id"
            ]
            == camera["id"]
        )
    end = base + "/bindings/" + channel["id"] + "/end"
    assert client.put(end, json={"ends_at": ref["starts_at"]}).status_code == 409
    assert client.put(end, json={"ends_at": ref["ends_at"]}).status_code == 200
    assert (
        client.put(
            base + "/locations/" + floor["id"], json={"name": "Lobby"}
        ).status_code
        == 200
    )
    snapshot = client.get(base).json()
    assert len(snapshot["cameras"]) == len(snapshot["bindings"]) == 8
    assert "secret_ref" not in snapshot["sources"][0]
    assert (
        conn.scalar(
            text("select count(*) from archive_segments where site_id=:site"),
            dict(site=site),
        )
        == 48
    )
    assert client.get(f"{root}/{other}").json()["cameras"] == []
