import pytest
from deployment.local import preflight, verify


def test_changed_package_file_fails_before_start(tmp_path):
    file = tmp_path / "model.pt"
    file.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Fingerprint mismatch"):
        verify(file, "0" * 64)


def test_offline_storage_checks(tmp_path, monkeypatch):
    import deployment.local as local

    monkeypatch.setattr(local, "PACKAGE", tmp_path)
    monkeypatch.setattr(local, "verify", lambda *args: None)
    (tmp_path / "requirements-worker.lock").write_text("")
    manifest = {"files": {"configs/pipeline.yaml": "test"}, "images": {}}
    state = tmp_path / "state"
    recordings = tmp_path / "archive"
    state.mkdir()
    with pytest.raises(ValueError, match="unavailable"):
        preflight(manifest, state, recordings, 1)
    recordings.mkdir()
    with pytest.raises(ValueError, match="separate"):
        preflight(manifest, state, state, 1)
    with pytest.raises(ValueError, match="Insufficient"):
        preflight(manifest, state, recordings, 10**20)
    assert not (state / "media").exists()
