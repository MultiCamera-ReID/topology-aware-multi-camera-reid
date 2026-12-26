"""Local archive discovery against an isolated migrated database."""

import os
from pathlib import Path

import av
import numpy as np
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


def make_video(path: Path, color_offset: int = 0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with av.open(str(path), mode="w", format="mp4") as container:
        stream = container.add_stream("mpeg4", rate=10)
        stream.width = 160
        stream.height = 96
        stream.pix_fmt = "yuv420p"
        for index in range(10):
            image = np.full(
                (96, 160, 3), (index * 10 + color_offset) % 256, dtype=np.uint8
            )
            frame = av.VideoFrame.from_ndarray(image, format="rgb24")
            for packet in stream.encode(frame):
                container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)


def test_discover_review_and_register_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCHIVE_ROOT", str(tmp_path))
    video = tmp_path / "CAM01" / "20260102_101200.mp4"
    make_video(video)

    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT current_database()")).startswith("m1_")

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as db:
                yield db

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                site = client.post(
                    "/v2/sites", json={"name": "Discovery QA", "timezone": "UTC"}
                ).json()
                source = client.post(
                    f"/v2/sites/{site['id']}/sources",
                    json={
                        "adapter": "local-folder",
                        "settings": {
                            "root": str(tmp_path),
                            "channel_paths": {"1": "CAM01"},
                            "filename_time_format": "%Y%m%d_%H%M%S",
                        },
                    },
                ).json()
                camera = client.post(
                    f"/v2/sites/{site['id']}/cameras", json={"name": "Camera 1"}
                ).json()
                assignment = client.post(
                    f"/v2/sites/{site['id']}/cameras/{camera['id']}/bindings",
                    json={
                        "source_id": source["id"],
                        "channel": "1",
                        "starts_at": "2026-01-01T00:00:00Z",
                    },
                )
                assert assignment.status_code == 201, assignment.text

                root = f"/v2/sites/{site['id']}/sources/{source['id']}/discovery"
                capability = client.get(root + "/capabilities")
                assert capability.status_code == 200, capability.text
                assert capability.json()["read_only"] is True
                assert capability.json()["root_available"] is True
                scanned = client.post(root, json={"limit": 10})
                assert scanned.status_code == 200, scanned.text
                item = scanned.json()["candidates"][0]
                assert item["channel_mapped"] is True
                assert item["starts_at"] == "2026-01-02T10:12:00+00:00"
                stat = video.stat()
                os.utime(video, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000))
                preview = client.post(
                    root + "/preview",
                    json={
                        "channel": "1",
                        "relative_path": item["relative_path"],
                        "observed_bytes": item["bytes"],
                        "observed_modified_ns": item["modified_ns"],
                    },
                )
                assert preview.status_code == 409, preview.text
                scanned = client.post(root, json={"limit": 10})
                item = scanned.json()["candidates"][0]
                preview = client.post(
                    root + "/preview",
                    json={
                        "channel": "1",
                        "relative_path": item["relative_path"],
                        "observed_bytes": item["bytes"],
                        "observed_modified_ns": item["modified_ns"],
                    },
                )
                assert preview.status_code == 200, preview.text
                assert preview.json()["codec"] == "mpeg4"
                assert len(preview.json()["jpeg_base64"]) > 100

                imported = client.post(
                    root + "/import",
                    json={
                        "channel": "1",
                        "relative_path": item["relative_path"],
                        "observed_bytes": item["bytes"],
                        "observed_modified_ns": item["modified_ns"],
                    },
                )
                assert imported.status_code == 200, imported.text
                assert imported.json()["created"] is True
                assert imported.json()["duration_us"] == 1_000_000
                repeated = client.post(
                    root + "/import",
                    json={
                        "channel": "1",
                        "relative_path": item["relative_path"],
                        "observed_bytes": item["bytes"],
                        "observed_modified_ns": item["modified_ns"],
                    },
                )
                assert repeated.status_code == 200, repeated.text
                assert repeated.json()["created"] is False
                assert repeated.json()["revision_id"] == imported.json()["revision_id"]
                assert (
                    client.post(root, json={"limit": 10}).json()["candidates"][0][
                        "registered"
                    ]
                    is True
                )
                make_video(video, color_offset=80)
                stat = video.stat()
                os.utime(video, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000))
                replacement = client.post(root, json={"limit": 10}).json()[
                    "candidates"
                ][0]
                assert replacement["changed_since_registration"] is True
                replaced = client.post(
                    root + "/import",
                    json={
                        "channel": "1",
                        "relative_path": replacement["relative_path"],
                        "observed_bytes": replacement["bytes"],
                        "observed_modified_ns": replacement["modified_ns"],
                    },
                )
                assert replaced.status_code == 200, replaced.text
                assert replaced.json()["created"] is True
                assert replaced.json()["revision_id"] != imported.json()["revision_id"]
                stat = video.stat()
                os.utime(video, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000))
                changed = client.post(root, json={"limit": 10}).json()["candidates"][0]
                assert changed["registered"] is False
                assert changed["changed_since_registration"] is True
                refreshed = client.post(
                    root + "/import",
                    json={
                        "channel": "1",
                        "relative_path": changed["relative_path"],
                        "observed_bytes": changed["bytes"],
                        "observed_modified_ns": changed["modified_ns"],
                    },
                )
                assert refreshed.status_code == 200, refreshed.text
                assert refreshed.json()["created"] is False
                assert (
                    client.post(root, json={"limit": 10}).json()["candidates"][0][
                        "registered"
                    ]
                    is True
                )
                assert (
                    conn.scalar(
                        text(
                            "SELECT count(*) FROM archive_segments WHERE site_id=:site"
                        ),
                        {"site": site["id"]},
                    )
                    == 2
                )
                assert (
                    conn.scalar(
                        text(
                            """SELECT count(*) FROM archive_segments s
                        JOIN archive_revision_status r ON r.revision_id=s.revision_id
                        WHERE s.site_id=:site AND r.current_revision"""
                        ),
                        {"site": site["id"]},
                    )
                    == 1
                )
                video.unlink()
                missing = client.post(root + "/reconcile", json={"limit": 10}).json()
                assert missing["checked_count"] == 1
                assert missing["missing"][0]["relative_path"] == item["relative_path"]
                assert (
                    conn.scalar(
                        text(
                            """SELECT available FROM archive_revision_status
                        WHERE revision_id=:revision"""
                        ),
                        {"revision": replaced.json()["revision_id"]},
                    )
                    is True
                )
                outside = client.post(
                    root + "/import",
                    json={
                        "channel": "1",
                        "relative_path": "../outside.mp4",
                        "observed_bytes": 0,
                        "observed_modified_ns": "0",
                    },
                )
                assert outside.status_code == 422
        finally:
            app.dependency_overrides.pop(get_db_session)
