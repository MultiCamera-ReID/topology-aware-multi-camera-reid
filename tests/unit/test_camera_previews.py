from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.api import runs
from fastapi import HTTPException


def test_scoped_previews(tmp_path, monkeypatch):
    root = tmp_path / "frames"
    root.mkdir()
    monkeypatch.setattr(runs, "REPLAY", tmp_path)
    payload = dict(start=8400, end=8402, mode="scout", sources=[dict(camera=1)])

    def fetch(session, rid, completed):
        assert completed
        return SimpleNamespace(payload=payload)

    monkeypatch.setattr(runs, "fetch", fetch)
    rid = uuid4()
    with pytest.raises(HTTPException) as missing:
        runs.previews(rid, None)
    assert missing.value.status_code == 503
    (tmp_path / "clock.json").write_text(
        '{"8402":{"1":2},"8400":{"1":0,"2":1},"8399":{"1":5}}'
    )
    assert runs.previews(rid, None) == [dict(frame=8400, times={"1": 0})]
    for frame, camera in [(8400, 2), (8402, 1), (8399, 1), (8400, 1), (8401, 1)]:
        with pytest.raises(HTTPException) as denied:
            runs.preview(rid, frame, camera, None)
        assert denied.value.status_code == 404
    (root / "8400-1.jpg").write_bytes(b"fixture")
    assert runs.preview(rid, 8400, 1, None).path == root / "8400-1.jpg"
    payload["mode"] = "video"
    assert runs.previews(rid, None) == []
    with pytest.raises(HTTPException) as video:
        runs.preview(rid, 8400, 1, None)
    assert video.value.status_code == 404
