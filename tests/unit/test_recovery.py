import json
from types import SimpleNamespace

import pytest
from deployment import recovery


@pytest.fixture
def snapshot(tmp_path):
    root = tmp_path / "backup"
    root.mkdir()
    for folder in ("media", "videos"):
        (root / folder).mkdir()
    (tmp_path / "manifest.json").write_text("release")
    (root / "database.dump").write_bytes(b"dump")
    (root / "media" / "sample.jpg").write_bytes(b"photo")
    report = dict(
        format=recovery.FORMAT,
        package=recovery.digest(tmp_path / "manifest.json"),
        reserve=1,
        database_bytes=4,
        summary={"schema": "0033"},
        files=recovery.inventory(root),
    )
    (root / "snapshot.json").write_text(json.dumps(report))
    return root


@pytest.mark.parametrize("bad", ["database.dump", "media/sample.jpg", "videos/extra"])
def test_snapshot_detects_damage(snapshot, bad):
    assert recovery.validate(snapshot, snapshot.parent)["summary"]["schema"] == "0033"
    (snapshot / bad).write_bytes(b"edit")
    with pytest.raises(ValueError, match="checksums"):
        recovery.validate(snapshot, snapshot.parent)


def test_wrong_release_rejected(snapshot):
    (snapshot.parent / "manifest.json").write_text("different")
    with pytest.raises(ValueError, match="exact release"):
        recovery.validate(snapshot, snapshot.parent)


def test_state_and_archive_cannot_contain_snapshot(tmp_path):
    state = tmp_path / "state"
    archive = tmp_path / "archive"
    for destination in (state, state / "backup", archive, archive / "backup", tmp_path):
        with pytest.raises(ValueError, match="separate"):
            recovery.separate(destination, state, archive)


def test_low_space_preserves_reserve(monkeypatch, tmp_path):
    monkeypatch.setattr(
        recovery.shutil, "disk_usage", lambda p: SimpleNamespace(free=100)
    )
    with pytest.raises(ValueError, match="Insufficient"):
        recovery.check_space(tmp_path, 91, 10)


def test_cannot_backup_active_installation():
    commands = []

    def service(*args, **options):
        commands.append(args)
        return SimpleNamespace(stdout="backend")

    with pytest.raises(ValueError, match="Stop"):
        with recovery.database(service):
            pytest.fail("Running installation accepted")
    assert len(commands) == 1


def test_database_stops_after_failure():
    commands = []

    def service(*args, **options):
        commands.append(args)
        return SimpleNamespace(stdout="")

    with pytest.raises(RuntimeError):
        with recovery.database(service):
            raise RuntimeError("restore interrupted")
    assert commands[-1] == ("stop", "postgres")


def test_reconcile_changed_video(tmp_path, monkeypatch):
    from app.storage import reconcile_archive

    video = tmp_path / "clip.mp4"
    video.write_bytes(b"original")
    row = {"id": "revision", "available": True, "fingerprint": recovery.digest(video)}
    video.write_bytes(b"modified")
    monkeypatch.setattr(reconcile_archive, "source_path", lambda item: video)
    db = SimpleNamespace(
        scalars=lambda *args: ["site"],
        execute=lambda *args: SimpleNamespace(mappings=lambda: [row]),
    )
    with pytest.raises(ValueError, match="revision"):
        reconcile_archive.reconcile(db)
