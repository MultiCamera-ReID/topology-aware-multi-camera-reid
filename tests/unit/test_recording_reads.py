"""Full-file fingerprints must survive overlapping reads and platform fallback."""

import hashlib
import os
from threading import Event

import pytest
from app.storage.discovery import DiscoveryError, _fingerprint


def test_ordered_mount_reads(tmp_path, monkeypatch):
    data = b"".join(bytes([i]) * 1048576 for i in range(9)) + b"tail"
    path = tmp_path / "clip.mp4"
    path.write_bytes(data)
    expected = hashlib.sha256(data).hexdigest()
    second = Event()

    def read(fd, size, offset):
        if offset == 0:
            assert second.wait(5)
        elif offset == 1048576:
            second.set()
        return data[offset : offset + size]

    monkeypatch.setattr(os, "pread", read, raising=False)
    assert _fingerprint(path, len(data)) == expected
    assert second.is_set()
    monkeypatch.delattr(os, "pread")
    assert _fingerprint(path, len(data)) == expected


def test_incomplete_read_aborts_registration(tmp_path, monkeypatch):
    path = tmp_path / "clip.mp4"
    path.touch()
    monkeypatch.setattr(os, "pread", lambda *_: b"", raising=False)
    with pytest.raises(DiscoveryError, match="Incomplete recording read"):
        _fingerprint(path, 8 * 1048576)
