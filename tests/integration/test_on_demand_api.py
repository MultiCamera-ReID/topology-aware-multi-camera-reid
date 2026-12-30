"""Persistent on-demand plans, shared jobs, and fenced worker operations."""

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


def seed_source_file(
    conn, site_id, source_id, recording, relative_path, fingerprint, path
):
    stat = path.stat()
    conn.execute(
        text(
            """INSERT INTO archive_source_files(
                site_id,source_id,recording_id,external_key,file_bytes,
                modified_ns,fingerprint,revision_id)
            VALUES (:site,:source,:recording,:external_key,:bytes,:modified,
                    :fingerprint,:revision)"""
        ),
        {
            "site": site_id,
            "source": source_id,
            "recording": recording["recording_id"],
            "external_key": relative_path,
            "bytes": stat.st_size,
            "modified": stat.st_mtime_ns,
            "fingerprint": fingerprint,
            "revision": recording["revision_id"],
        },
    )


def test_plan_subscribe_pause_resume_and_workers(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    (tmp_path / "CAM01").mkdir()
    (tmp_path / "CAM01" / "lobby-test.mp4").write_bytes(b"fixture media placeholder")
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_database()")).startswith("m1_")

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "On Demand QA", "timezone": "UTC"}
                ).json()
                camera = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "Lobby"}
                ).json()
                source = client.post(
                    f"/v2/sites/{site['id']}/sources",
                    json={
                        "adapter": "local-folder",
                        "settings": {
                            "root": str(tmp_path),
                            "channel_paths": {"1": "CAM01"},
                            "secret_token": "never-return-this",
                        },
                    },
                ).json()
                binding = client.post(
                    f"/v2/sites/{site['id']}/cameras/{camera['id']}/bindings",
                    json={
                        "source_id": source["id"],
                        "channel": "1",
                        "starts_at": "2026-01-01T00:00:00Z",
                    },
                ).json()
                registered = client.post(
                    f"/v2/sites/{site['id']}/recordings",
                    json={
                        "binding_id": binding["id"],
                        "external_key": "CAM01/lobby-test.mp4",
                        "fingerprint": "a" * 64,
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:10:00Z",
                        "clock_revision": "confirmed-v1",
                    },
                )
                assert registered.status_code == 200, registered.text
                seed_source_file(
                    conn,
                    site["id"],
                    source["id"],
                    registered.json(),
                    "CAM01/lobby-test.mp4",
                    "a" * 64,
                    tmp_path / "CAM01" / "lobby-test.mp4",
                )
                scope = {
                    "camera_ids": [camera["id"]],
                    "starts_at": "2026-01-02T10:02:00Z",
                    "ends_at": "2026-01-02T10:12:00Z",
                    "features": {
                        "appearance": "app-weights-v1",
                        "tracking": "tracker-v1",
                    },
                }
                plan_url = f"/v2/sites/{site['id']}/work-plans"
                plan = client.post(plan_url, json=scope)
                assert plan.status_code == 200, plan.text
                assert plan.json()["segment_count"] == 2
                assert plan.json()["work_counts"] == {
                    "cached": 0,
                    "shared": 0,
                    "to_queue": 4,
                }
                assert plan.json()["coverage"][0]["missing_seconds"] == 120
                plan_id = plan.json()["id"]
                submit_url = f"{plan_url}/{plan_id}/submit"
                request_a = client.post(
                    submit_url, headers={"Idempotency-Key": "scope-a"}
                )
                assert request_a.status_code == 202, request_a.text
                request_a = request_a.json()
                request_b = client.post(
                    submit_url, headers={"Idempotency-Key": "scope-b"}
                ).json()
                assert request_a["id"] != request_b["id"]
                repeated = client.post(
                    submit_url, headers={"Idempotency-Key": "scope-a"}
                ).json()
                assert repeated["id"] == request_a["id"]
                assert request_b["work"]["total"] == 4

                request_a_url = (
                    f"/v2/sites/{site['id']}/work-requests/{request_a['id']}"
                )
                assert (
                    client.post(request_a_url + "/pause").json()["status"] == "paused"
                )
                claim = client.post(
                    "/v2/processing/claim",
                    json={"worker_id": "worker-a", "lease_seconds": 90},
                )
                assert claim.status_code == 200, claim.text
                work = claim.json()["work"]
                assert work["stage"] == "tracking"
                assert work["adapter"] == "local-folder"
                assert "secret_token" not in work["source_settings"]
                assert work["camera_id"] == camera["id"]
                assert (
                    client.post(
                        f"/v2/processing/{work['work_id']}/renew",
                        json={"worker_id": "worker-a", "attempt": work["attempt"]},
                    ).status_code
                    == 200
                )
                assert (
                    client.post(
                        f"/v2/processing/{work['work_id']}/complete",
                        json={
                            "worker_id": "worker-a",
                            "attempt": work["attempt"],
                            "output_count": 0,
                        },
                    ).status_code
                    == 200
                )

                claimed = 1
                while True:
                    response = client.post(
                        "/v2/processing/claim",
                        json={"worker_id": "worker-a", "lease_seconds": 90},
                    )
                    next_work = response.json()["work"]
                    if next_work is None:
                        break
                    if next_work["stage"] == "appearance":
                        assert (
                            conn.scalar(
                                text(
                                    """SELECT state FROM archive_feature_work
                                WHERE segment_id=:segment AND stage='tracking'"""
                                ),
                                {"segment": next_work["segment_id"]},
                            )
                            == "complete"
                        )
                    completed = client.post(
                        f"/v2/processing/{next_work['work_id']}/complete",
                        json={
                            "worker_id": "worker-a",
                            "attempt": next_work["attempt"],
                            "output_count": 0,
                        },
                    )
                    assert completed.status_code == 200, completed.text
                    claimed += 1
                assert claimed == 4
                assert (
                    client.post(request_a_url + "/resume").json()["status"] == "partial"
                )
                assert (
                    client.post(
                        f"/v2/sites/{site['id']}/work-requests/{request_b['id']}/cancel"
                    ).json()["status"]
                    == "cancelled"
                )
        finally:
            app.dependency_overrides.pop(get_db_session)


def test_worker_attempt_fence_retries_failed_work(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    (tmp_path / "CAM01").mkdir()
    (tmp_path / "CAM01" / "door-test.mp4").write_bytes(b"fixture media placeholder")
    with get_engine().connect() as conn:

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "Lease QA", "timezone": "UTC"}
                ).json()
                camera = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "Door"}
                ).json()
                source = client.post(
                    f"/v2/sites/{site['id']}/sources",
                    json={
                        "adapter": "local-folder",
                        "settings": {
                            "root": str(tmp_path),
                            "channel_paths": {"door": "CAM01"},
                            "secret_token": "never-return-this",
                        },
                    },
                ).json()
                binding = client.post(
                    f"/v2/sites/{site['id']}/cameras/{camera['id']}/bindings",
                    json={
                        "source_id": source["id"],
                        "channel": "door",
                        "starts_at": "2026-01-01T00:00:00Z",
                    },
                ).json()
                registered = client.post(
                    f"/v2/sites/{site['id']}/recordings",
                    json={
                        "binding_id": binding["id"],
                        "external_key": "CAM01/door-test.mp4",
                        "fingerprint": "b" * 64,
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:05:00Z",
                        "clock_revision": "confirmed-v1",
                    },
                )
                seed_source_file(
                    conn,
                    site["id"],
                    source["id"],
                    registered.json(),
                    "CAM01/door-test.mp4",
                    "b" * 64,
                    tmp_path / "CAM01" / "door-test.mp4",
                )
                plan = client.post(
                    f"/v2/sites/{site['id']}/work-plans",
                    json={
                        "camera_ids": [camera["id"]],
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:05:00Z",
                        "features": {"tracking": "tracker-v1"},
                    },
                ).json()
                client.post(
                    f"/v2/sites/{site['id']}/work-plans/{plan['id']}/submit",
                    headers={"Idempotency-Key": "lease-check"},
                )
                first = client.post(
                    "/v2/processing/claim",
                    json={"worker_id": "worker-old"},
                ).json()["work"]
                failed = client.post(
                    f"/v2/processing/{first['work_id']}/fail",
                    json={
                        "worker_id": "worker-old",
                        "attempt": first["attempt"],
                        "reason": "test failure",
                    },
                )
                assert failed.status_code == 200
                second = client.post(
                    "/v2/processing/claim",
                    json={"worker_id": "worker-new"},
                ).json()["work"]
                assert second["attempt"] == first["attempt"] + 1
                stale = client.post(
                    f"/v2/processing/{first['work_id']}/complete",
                    json={
                        "worker_id": "worker-old",
                        "attempt": first["attempt"],
                        "output_count": 1,
                    },
                )
                assert stale.status_code == 409
                assert (
                    client.post(
                        f"/v2/processing/{second['work_id']}/complete",
                        json={
                            "worker_id": "worker-new",
                            "attempt": second["attempt"],
                            "output_count": 0,
                        },
                    ).status_code
                    == 200
                )
        finally:
            app.dependency_overrides.pop(get_db_session)


def test_plan_reports_missing_archive_without_creating_work():
    with get_engine().connect() as conn:

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "Coverage QA", "timezone": "UTC"}
                ).json()
                camera = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "Unrecorded"}
                ).json()
                plan = client.post(
                    f"/v2/sites/{site['id']}/work-plans",
                    json={
                        "camera_ids": [camera["id"]],
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:10:00Z",
                        "features": {"tracking": "tracker-v1"},
                    },
                )
                assert plan.status_code == 200, plan.text
                assert plan.json()["segment_count"] == 0
                assert plan.json()["coverage"][0]["missing_seconds"] == 600
                assert plan.json()["can_submit"] is True
                request = client.post(
                    f"/v2/sites/{site['id']}/work-plans/{plan.json()['id']}/submit",
                    headers={"Idempotency-Key": "no-footage"},
                )
                assert request.status_code == 202, request.text
                assert request.json()["status"] == "partial"
                assert request.json()["work"]["total"] == 0
        finally:
            app.dependency_overrides.pop(get_db_session)


def test_file_changed_after_plan_is_blocked_at_worker_claim(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    folder = tmp_path / "CAM01"
    folder.mkdir()
    media = folder / "clip.mp4"
    media.write_bytes(b"registered")
    with get_engine().connect() as conn:

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "Changed File QA", "timezone": "UTC"}
                ).json()
                camera = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "Loading bay"}
                ).json()
                source = client.post(
                    f"/v2/sites/{site['id']}/sources",
                    json={
                        "adapter": "local-folder",
                        "settings": {
                            "root": str(tmp_path),
                            "channel_paths": {"1": "CAM01"},
                        },
                    },
                ).json()
                binding = client.post(
                    f"/v2/sites/{site['id']}/cameras/{camera['id']}/bindings",
                    json={
                        "source_id": source["id"],
                        "channel": "1",
                        "starts_at": "2026-01-01T00:00:00Z",
                    },
                ).json()
                recording = client.post(
                    f"/v2/sites/{site['id']}/recordings",
                    json={
                        "binding_id": binding["id"],
                        "external_key": "CAM01/clip.mp4",
                        "fingerprint": "c" * 64,
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:05:00Z",
                        "clock_revision": "confirmed-v1",
                    },
                ).json()
                seed_source_file(
                    conn,
                    site["id"],
                    source["id"],
                    recording,
                    "CAM01/clip.mp4",
                    "c" * 64,
                    media,
                )
                plan = client.post(
                    f"/v2/sites/{site['id']}/work-plans",
                    json={
                        "camera_ids": [camera["id"]],
                        "starts_at": "2026-01-02T10:00:00Z",
                        "ends_at": "2026-01-02T10:05:00Z",
                        "features": {"tracking": "tracker-v1"},
                    },
                ).json()
                request = client.post(
                    f"/v2/sites/{site['id']}/work-plans/{plan['id']}/submit",
                    headers={"Idempotency-Key": "source-race"},
                ).json()
                media.write_bytes(b"file replaced after planning")
                claim = client.post(
                    "/v2/processing/claim", json={"worker_id": "worker-race"}
                ).json()
                assert claim["work"] is None
                assert claim["blocked_work"]["reason"].startswith("Source changed")
                status = client.get(
                    f"/v2/sites/{site['id']}/work-requests/{request['id']}"
                ).json()
                assert status["work"]["blocked"] == 1
                assert "Source changed" in status["work_issues"][0]["error_text"]
        finally:
            app.dependency_overrides.pop(get_db_session)
