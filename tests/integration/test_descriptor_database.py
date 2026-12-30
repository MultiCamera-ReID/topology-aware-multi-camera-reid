"""Real API and pgvector integration using generated data inside a rollback."""

import json
import os
from uuid import uuid4

import networkx as nx
import numpy as np
import pytest
from app.api.main import app
from app.pipeline.verify import verify
from app.reid.encoder import model_config
from app.storage import legacy_run_schema as db
from app.storage.database import get_db_session, get_engine
from app.topology.geometry import digest
from app.topology.versions import UNKNOWN
from fastapi.testclient import TestClient
from PIL import Image
from scripts.processing.camera_graph import configured
from sqlalchemy import select
from sqlalchemy.orm import Session

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("RUN_DB_INTEGRATION") != "1",
        reason="Disposable migrated PostgreSQL required",
    ),
]


@pytest.fixture
def api():
    with get_engine().connect() as conn:
        transaction = conn.begin()

        def session():
            with Session(conn, join_transaction_mode="create_savepoint") as current:
                yield current

        app.dependency_overrides[get_db_session] = session
        try:
            with TestClient(app) as client:
                yield client, conn
        finally:
            app.dependency_overrides.pop(get_db_session)
            transaction.rollback()


def fixture_run(tmp, rid, attempt, broken=False):
    folder = tmp / rid / str(attempt)
    run = folder / "tracking" / rid
    assoc = folder / "association"
    assoc.mkdir(parents=True)
    (run / "crops").mkdir(parents=True)

    def write(path, obj):
        path.write_text(json.dumps(obj))

    def rows(path, data):
        path.write_text("".join(json.dumps(x) + "\n" for x in data))

    cameras = [0, 1, 2]
    keys = [f"{rid}-c{i}-t1" for i in cameras]
    counts = dict(frames=1, detections=1, crops=1, tracks=1, excluded=0)
    model = model_config()
    write(
        run / "manifest.json",
        dict(
            args=dict(
                run_id=rid,
                dataset="video",
                sequence=1,
                start_frame=0,
                end_frame=1,
                cameras=cameras,
            ),
            encoder=model,
            status="complete",
            inputs={c: dict(path=f"{c}.avi", offset_us=0) for c in cameras},
            config=dict(selection=dict(max_samples=3)),
            cameras=dict.fromkeys(cameras, counts),
        ),
    )
    frames = [dict(frame=0, camera=c, timestamp_us=0, detections=[{}]) for c in cameras]
    rows(run / "detections.jsonl", frames)
    obs = dict(frame=0, width=6, height=9, timestamp_us=0)
    rows(
        run / "tracklets.jsonl",
        [
            dict(camera=i, key=k, local_id=1, observations=[obs], exclusion=None)
            for i, k in enumerate(keys)
        ],
    )
    crops = [
        dict(
            camera=i,
            key=k,
            path=f"crops/{k}-0.png",
            box=[0, 0, 6, 9],
            quality=1,
            frame=0,
            timestamp_us=0,
        )
        for i, k in enumerate(keys)
    ]
    for item in crops:
        Image.new("RGB", (6, 9)).save(run / item["path"])
    rows(run / "observations.jsonl", crops)
    vectors = np.eye(3, 1280, dtype=np.float32)
    vectors[2, :3] = [0.8, 0, 0.6]
    np.savez(
        run / "descriptors.npz", keys=keys, vectors=vectors, model=json.dumps(model)
    )
    graph = nx.node_link_data(
        configured(dict(version=UNKNOWN, cameras=cameras, edges=[])), edges="edges"
    )
    write(assoc / "graph.json", graph)
    write(
        assoc / "association.json",
        dict(
            inputs=verify(run)["hashes"],
            actions={},
            graph_sha256=digest(assoc / "graph.json"),
            graph=graph["graph"]["id"],
        ),
    )
    write(assoc / "verification.json", dict(candidates=4 if broken else 3))
    write(assoc / "memberships.json", dict(combined={k: k for k in keys}))
    rows(
        assoc / "journeys.jsonl",
        [
            dict(
                identity=k,
                timeline=[dict(key=k, start=0, end=0)],
                crops=[c],
                links=[],
                confidence=None,
            )
            for k, c in zip(keys, crops, strict=True)
        ],
    )
    import gzip

    with gzip.open(assoc / "decisions.jsonl.gz", "wt") as stream:
        from itertools import combinations

        for a, b in combinations(keys, 2):
            stream.write(
                json.dumps(
                    dict(
                        a=a,
                        b=b,
                        graph=graph["graph"]["id"],
                        cosine=float(vectors[keys.index(a)] @ vectors[keys.index(b)]),
                        variants=dict(combined=[0, "appearance", "below_floor"]),
                    )
                )
                + "\n"
            )
    return keys, vectors


def test_api(api, tmp_path, monkeypatch):
    client, conn = api
    monkeypatch.chdir(tmp_path)
    data = dict(
        mode="video",
        start=0,
        end=1,
        sources=[dict(camera=i, file=f"{i}.avi") for i in range(3)],
    )

    def register(key, body=data):
        return client.post("/v1/runs", headers={"Idempotency-Key": key}, json=body)

    key = str(uuid4())
    rid = register(key).json()["id"]
    assert register(key).json()["id"] == rid
    assert register(key, dict(data, end=2)).status_code == 409
    base = f"/v1/runs/{rid}"
    assert client.get(base + "/tracks").status_code == 409

    def claim(path):
        lease = dict(token=str(uuid4()))
        job = client.post(path + "/claim", json=lease).json()
        assert (
            client.post(path + "/claim", json=dict(token=str(uuid4()))).status_code
            == 409
        )
        assert (
            client.post(
                path + "/progress", json=dict(lease, stage="evaluation")
            ).status_code
            == 409
        )
        for stage in ["tracking", "association", "evaluation"]:
            assert client.post(
                path + "/progress", json=dict(lease, stage=stage)
            ).is_success
        return lease, job["attempt"]

    lease, n = claim(base)
    fixture_run(tmp_path / "artifacts/jobs", rid, n, broken=True)
    assert client.post(base + "/ingest", json=lease).status_code == 422
    assert client.get(base).json()["status"] == "failed"
    assert (
        conn.execute(select(db.tracks).where(db.tracks.c.run_id == rid)).first() is None
    )
    lease, n = claim(base)
    keys, vectors = fixture_run(tmp_path / "artifacts/jobs", rid, n)
    job = client.post(base + "/ingest", json=lease).json()
    assert job["status"] == "completed"
    assert client.post(base + "/ingest", json=lease).json() == job
    assert len(client.get(base + "/tracks").json()) == 3
    frame = client.get(base + "/frame/0").json()
    from app.api import playback

    monkeypatch.setattr(playback, "ROOT", tmp_path / "playback")
    folder = playback.ROOT / rid / str(n)
    folder.mkdir(parents=True)
    (folder / "0.mp4").write_bytes(b"0123456789")
    (folder / "0.json").write_text(
        json.dumps(dict(width=160, height=96, period=100000, timeline=[[0, 0]]))
    )
    url = base + "/playback"
    assert client.get(url).json()[0]["timeline"] == [[0, 0]]
    part = client.get(url + "/0/video", headers={"Range": "bytes=3-5"})
    assert part.status_code == 206 and part.content == b"345"
    assert client.get(url + "/1/video").status_code == 404
    assert client.get(url + "/7/video").status_code == 404
    assert client.get(url + "/0/overlays?start=0&end=1").json() == [
        r for r in frame if r["camera"] == 0
    ]
    assert client.get(url + "/0/overlays?start=0&end=65").status_code == 422
    people = client.get(base + "/people").json()
    assert set(people) == set(keys)
    assert sorted(person["number"] for person in people.values()) == [1, 2, 3]
    assert people == client.get(base + "/people").json()
    assert {item["track"] for item in frame} == set(keys)
    assert client.get(base + "/frame/1").status_code == 404
    scores = client.get(base + "/ranking", params={"track": keys[0]}).json()
    assert not scores["appearance"] and scores["combined"] == scores["rejected"]
    assert set(scores) == {"appearance", "combined", "rejected"}
    for order in ("appearance", "combined"):
        review = client.get(
            base + "/match-review", params={"track": keys[0], "order": order}
        ).json()
        assert review["total"] == 2 and review["confidence"] is None
        assert [r["track"] for r in review["items"]] == [keys[2], keys[1]]
        for item in review["items"]:
            assert item["barrier"] == "unknown_route"
            assert item["combined"] == item["appearance"]
    assert (
        client.get(base + "/ranking", params={"track": "missing"}).json()["combined"]
        == []
    )
    layout = dict(
        positions={str(i): [0.5, 0.5] for i in range(3)},
        routes=[
            dict(source=0, target=2, kind="overlap", minimum=0, maximum=10, speed=2)
        ],
    )
    revision = client.post(base + "/maps", json=layout).json()
    assert client.post(base + "/maps/" + revision["id"] + "/associate").is_success
    reviewed = client.get(
        base + "/match-review", params=dict(track=keys[0], revision_id=revision["id"])
    ).json()
    assert reviewed["graph"] == revision["scoring"]
    assert reviewed["items"][0]["review_action"] == "accepted"
    assert reviewed["items"][0]["same_group"]
    assert client.get(base + "/people").json() == people
    query = dict(track=keys[0], model_id=job["model_id"])
    result = client.post(base + "/search", json=query).json()
    assert [h["track"] for h in result] == [keys[2], keys[1]]
    assert np.allclose([h["cosine"] for h in result], vectors[[2, 1]] @ vectors[0])
    assert client.post(base + "/search", json=dict(query, exclude=[1, 2])).json() == []
    assert (
        client.post(base + "/search", json=dict(query, exclude=[7])).status_code == 422
    )
    assert (
        client.post(base + "/search", json=dict(query, model_id="bad")).status_code
        == 409
    )
    assert (
        client.post(
            base + "/search", json=dict(model_id=job["model_id"], vector=[1])
        ).status_code
        == 422
    )
    assert client.get(base + "/identities/" + keys[0]).json()["identity"] == keys[0]
    assert client.get(base + "/crops/" + keys[0] + "/0").status_code == 200
    models = client.get("/v1/models").json()
    encoder_id = next(k for k, v in models.items() if v == model_config())
    replay = dict(data, parent_id=rid, encoder_id=encoder_id)
    assert register(str(uuid4()), replay).is_success
    assert register(str(uuid4()), dict(replay, end=3)).status_code == 422
    assert register(str(uuid4()), dict(replay, encoder_id="0" * 64)).status_code == 422
    assert client.get(base + "/comparison").status_code == 409
    second = register(str(uuid4())).json()["id"]
    path = f"/v1/runs/{second}"
    lease, n = claim(path)
    fixture_run(tmp_path / "artifacts/jobs", second, n)
    assert client.post(path + "/ingest", json=lease).is_success
    assert client.post(path + "/search", json=query).status_code == 404
    assert client.get(path + "/identities/" + keys[0]).status_code == 404
    assert client.get(path + "/crops/" + keys[0] + "/0").status_code == 404


def test_expired_lease(api):
    from datetime import UTC, datetime, timedelta

    client, conn = api
    registered = client.post(
        "/v1/runs",
        headers={"Idempotency-Key": str(uuid4())},
        json=dict(mode="scout", sources=[dict(camera=0)], start=7800, end=7801),
    )
    rid = registered.json()["id"]
    base = f"/v1/runs/{rid}"
    stale = dict(token=str(uuid4()))
    assert client.post(base + "/claim", json=stale).is_success
    assert client.post(
        base + "/progress", json=dict(stale, stage="tracking")
    ).is_success
    conn.execute(
        db.runs.update()
        .where(db.runs.c.id == rid)
        .values(expires=datetime.now(UTC) - timedelta(seconds=1))
    )
    replacement = dict(token=str(uuid4()))
    resumed = client.post(base + "/claim", json=replacement).json()
    assert resumed["attempt"] == 2 and resumed["checkpoint"] == {"tracking": 1}
    assert client.post(base + "/progress", json=stale).status_code == 409
    assert client.post(base + "/ingest", json=stale).status_code == 409
    assert client.post(base + "/ingest", json=replacement).status_code == 409


def test_recording_sessions(api, tmp_path, monkeypatch):
    import hashlib
    import io

    import av
    from app.api import sessions

    client, _ = api
    monkeypatch.setattr(sessions, "ROOT", tmp_path)
    buf = io.BytesIO()
    with av.open(buf, "w", format="mp4") as video:
        stream = video.add_stream("libx264", rate=10)
        stream.width, stream.height = 160, 96
        stream.pix_fmt = "yuv420p"
        frame = av.VideoFrame.from_ndarray(
            np.zeros((96, 160, 3), np.uint8), format="rgb24"
        )
        video.mux(stream.encode(frame))
        video.mux(stream.encode())
    data = buf.getvalue()
    base = "/v1/sessions"
    header = dict(name="Gate", start="2026-01-01T10:00:00", timezone="UTC")
    assert client.post(base, json=dict(header, timezone="Invalid")).status_code == 422
    a, b = [base + "/" + client.post(base, json=header).json()["id"] for _ in range(2)]

    def put(path=a, slot=0, rev=1, file="gate.mp4", body=data, headers=None):
        return client.put(
            f"{path}/media/{slot}",
            params=dict(filename=file, name="East", revision=rev),
            content=body,
            headers=headers,
        )

    assert put(file="../gate.mp4").status_code == 422
    assert put(slot=8).status_code == 422
    assert put(slot=-1).status_code == 422
    assert put(body=b"bad").status_code == 422
    assert put(headers={"Content-Length": str(len(data) + 1)}).status_code == 400
    with monkeypatch.context() as patch:
        patch.setattr(sessions, "RESERVE", 10**20)
        assert put().status_code == 507
        patch.setattr(sessions, "MAX_BYTES", 1)
        assert put().status_code == 413
    assert not list(tmp_path.rglob("*.part"))
    assert put().status_code == put(b).status_code == 201
    assert put(rev=2).status_code == put(slot=1, rev=2).status_code == 409
    assert len(list(tmp_path.glob("*.mp4"))) == 2
    camera = client.get(a).json()["cameras"][0]
    media = camera["media"]
    assert media["sha256"] == hashlib.sha256(data).hexdigest()
    assert media["width"] == 160 and media["duration_us"] > 0
    url = "/media/" + media["id"]
    assert client.get(b + url).status_code == 404
    assert client.get(a + url, headers={"Range": "bytes=0-9"}).content == data[:10]
    edit = dict(
        header,
        revision=2,
        cameras=[dict(id=camera["id"], name="West", offset_us=-250000)],
    )
    assert client.put(a, json=edit).json()["cameras"][0]["offset_us"] == -250000
    assert client.put(a, json=edit).status_code == 409
    assert client.get(a + "/revisions/2").json()["cameras"][0]["offset_us"] == 0
    assert client.delete(a + "?revision=3").status_code == 409
    assert client.delete(a + url + "?revision=3").status_code == 200
    assert client.delete(a + "?revision=4").is_success
    assert len(list(tmp_path.glob("*.mp4"))) == 1

    assert client.post(b + "/start", json={"revision": 1}).status_code == 409
    job = client.post(b + "/start", json={"revision": 2}).json()
    rid = job["id"]
    assert client.post(b + "/start", json={"revision": 2}).json()["id"] == rid
    assert job["payload"]["sources"][0]["sha256"] == media["sha256"]
    assert client.delete(b + "?revision=2").status_code == 409
    assert client.put(b, json=edit).status_code == 409
    run = "/v1/runs/" + rid
    controls = base + "/jobs/" + rid
    assert client.get(controls).json()["media"]
    assert not client.get(controls).json()["indexed"]
    assert rid in client.post("/v1/queue/poll").json()
    assert client.post(controls + "/cancel", json={"attempt": 0}).is_success
    assert rid not in client.post("/v1/queue/poll").json()
    token = str(uuid4())
    assert (
        client.post(run + "/claim", json={"token": token, "queued": True}).status_code
        == 409
    )
    assert client.post(controls + "/retry", json={"attempt": 0}).is_success
    assert client.post(run + "/claim", json={"token": token, "queued": True}).is_success
    assert client.post(
        run + "/progress", json={"token": token, "stage": "tracking"}
    ).is_success
    assert client.post(controls + "/cancel", json={"attempt": 0}).status_code == 409
    assert client.post(controls + "/cancel", json={"attempt": 1}).is_success
    assert client.post(run + "/progress", json={"token": token}).status_code == 409
    retry = client.post(controls + "/retry", json={"attempt": 1}).json()
    assert retry["status"] == "pending" and retry["checkpoint"] == {"tracking": 1}
