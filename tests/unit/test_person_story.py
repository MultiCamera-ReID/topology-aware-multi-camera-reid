"""Exercise run/identity isolation and stable pagination on recorded rows."""

import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from app.api import runs
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session


@pytest.fixture
def recording(monkeypatch):
    rid = uuid4()
    engine = create_engine("sqlite://")
    monkeypatch.setattr(
        runs, "fetch", lambda session, rid, completed: SimpleNamespace(id=str(rid))
    )
    with Session(engine) as session:
        session.execute(
            text("CREATE TABLE tracklets(run_id,key,camera,identity,exclusion)")
        )
        session.execute(
            text("CREATE TABLE observations(run_id,track,frame,timestamp_us,payload)")
        )
        for run, key, cam, person, frames in [
            (rid, "a", 0, "one", [1, 2]),
            (rid, "b", 1, "one", [1, 3]),
            (rid, "c", 0, "one", [5]),
            (rid, "d", 2, "two", [1]),
            (uuid4(), "a", 3, "one", [1, 8]),
        ]:
            session.execute(
                text("INSERT INTO tracklets VALUES(:run,:key,:cam,:person,NULL)"),
                dict(run=str(run), key=key, cam=cam, person=person),
            )
            for frame in frames:
                session.execute(
                    text(
                        "INSERT INTO observations VALUES(:run,:key,:frame,:us,:payload)"
                    ),
                    dict(
                        run=str(run),
                        key=key,
                        frame=frame,
                        us=frame * 1000,
                        payload=json.dumps(
                            dict(frame=frame, timestamp_us=frame * 1000)
                        ),
                    ),
                )
        yield rid, session


def test_person_pages_preserve_simultaneous_and_repeated_visits(recording):
    rid, session = recording
    pages = [runs.detections(rid, "one", session, offset=i, limit=2) for i in (0, 2, 4)]
    assert [page["more"] for page in pages] == [True, True, False]
    assert [
        (item["track"], item["frame"]) for page in pages for item in page["items"]
    ] == [("a", 1), ("b", 1), ("a", 2), ("b", 3), ("c", 5)]


def test_observation_window_cannot_cross_runs_or_people(recording):
    rid, session = recording
    for key, frame in [("a", 8), ("d", 1)]:
        with pytest.raises(HTTPException) as error:
            runs.sighting_window(rid, "one", key, session, frame)
        assert error.value.status_code == 404
    data = runs.sighting_window(rid, "one", "a", session, 2)
    assert data["frame"] == 2
    assert [item["frame"] for item in data["items"]] == [1, 2]
    assert all(item["camera"] == 0 for item in data["items"])
