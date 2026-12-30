"""Search review replay stores references only and verifies the original evidence."""

from uuid import uuid4

import pytest
from app.api import search_replay
from fastapi import HTTPException


def test_replay_preserves_ranks_and_discards_input_bytes(tmp_path, monkeypatch):
    rows = [
        dict(
            track_id=uuid4(),
            observation_id=uuid4(),
            media_id=uuid4(),
            similarity=score,
            ranks={"image": i},
            locator="sample.jpg",
            appearance_vector=[1.0],
            photo=b"private",
            query_vector=[0.3],
        )
        for i, score in enumerate([0.8, 0.4], 1)
    ]
    refs = search_replay.references(rows)
    assert set(refs[0]) == {"track", "observation", "media", "score", "ranks"}

    class Query:
        def execute(self, statement, params):
            return self

        def mappings(self):
            return reversed(rows)

    path = tmp_path / "sample.jpg"
    path.write_bytes(b"sample")
    monkeypatch.setattr(search_replay, "media_path", lambda *_: path)
    db, site, request = Query(), uuid4(), uuid4()
    restored = search_replay.restore_rows(db, site, request, refs)
    assert search_replay.references(restored) == refs
    assert search_replay.restore_rows(db, site, request, []) == []
    for field in ("observation", "media", "track"):
        with pytest.raises(HTTPException) as error:
            search_replay.restore_rows(
                db, site, request, [dict(refs[0], **{field: str(uuid4())})]
            )
        assert error.value.status_code == 410
    path.unlink()
    with pytest.raises(HTTPException) as error:
        search_replay.restore_rows(db, site, request, refs)
    assert error.value.status_code == 410
