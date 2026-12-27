from types import SimpleNamespace

from app.api.on_demand import ClaimRequest, claim_work
from app.storage import indexing_health


def test_disk_reserve_blocks_new_claims_and_recovers(monkeypatch):
    monkeypatch.setenv("ARCHIVE_INDEX_RESERVE_BYTES", "100")
    disk = SimpleNamespace(free=99, total=1000)
    monkeypatch.setattr(indexing_health, "disk_usage", lambda _path: disk)

    assert indexing_health.media_volume()["paused"]
    # A pressure-paused claim needs no database access.
    response = claim_work(ClaimRequest(worker_id="reserve-fixture"), object())
    assert response["work"] is None
    assert "reserve" in response["paused_reason"]

    disk.free = 101
    assert not indexing_health.media_volume()["paused"]


def test_worker_contact_ages_out(monkeypatch):
    from datetime import UTC, datetime, timedelta

    monkeypatch.setattr(indexing_health, "_contacts", {})
    indexing_health.note_contact("cpu-fixture")
    assert indexing_health.worker_health()["recent_workers"] == 1

    indexing_health._contacts["cpu-fixture"] = datetime.now(UTC) - timedelta(minutes=3)
    status = indexing_health.worker_health()
    assert status["recent_workers"] == 0
    assert status["last_seen"] is not None
