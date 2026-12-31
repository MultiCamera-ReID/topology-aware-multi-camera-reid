"""Archive plan, worker and search with in-memory transport and fake storage."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import numpy as np
import pytest
from app.api import archive_processing as processing
from app.api import archive_search, images, on_demand, search_plans
from app.api.on_demand import PlanRequest
from app.reid import registry
from fastapi import HTTPException
from scripts.processing import archive_worker as worker


@pytest.fixture
def candidate(monkeypatch, tmp_path):
    monkeypatch.setattr(registry, "STORE", tmp_path)
    data = tmp_path / "visual.npz"
    data.write_bytes(b"test")
    cfg = registry.tuned_config(
        registry.resolve(), dict(kind="stage2", archive_sha256=registry.digest(data))
    )
    mid = registry.fingerprint(cfg)
    folder = tmp_path / mid
    folder.mkdir()
    data.rename(folder / data.name)
    (folder / "model.json").write_text(json.dumps(cfg))
    monkeypatch.setenv("ARCHIVE_REID_MODEL", mid)
    return mid


def plan(features):
    return PlanRequest(
        camera_ids=[uuid4()],
        starts_at="2026-01-01T00:00:00Z",
        ends_at="2026-01-01T01:00:00Z",
        features=features,
    )


@pytest.mark.parametrize("mode", ["image", "combined", "text"])
def test_saved_plan_survives_default_switch(candidate, monkeypatch, mode):
    parsed = dict(
        intent="person_search",
        attributes={"colors": ["blue"]} if mode == "combined" else {},
    )
    search_plans.describe_input(parsed, None if mode == "text" else "revision")
    tuned = plan(search_plans.search_features(parsed)).features
    assert tuned["appearance"] == f"stage2:{candidate}:{tuned['tracking']}"
    monkeypatch.setenv("ARCHIVE_REID_MODEL", "base")
    frozen = search_plans.search_features(parsed)
    assert frozen["appearance"] == search_plans._fingerprint(
        {
            "model": registry.fingerprint(registry.resolve()),
            "tracking_pipeline": tuned["tracking"],
        }
    )
    assert frozen.get("semantic") == tuned.get("semantic")
    assert search_plans.search_features(parsed, tuned["appearance"]) == tuned
    monkeypatch.setenv("ARCHIVE_REID_MODEL", candidate)
    assert search_plans.search_features(parsed, frozen["appearance"]) == frozen
    with pytest.raises(ValueError):
        plan(dict(tuned, tracking="a" * 64))
    (registry.STORE / candidate / "visual.npz").unlink()
    with pytest.raises(HTTPException) as err:
        search_plans.search_features(parsed, tuned["appearance"])
    assert err.value.status_code == 503
    assert search_plans.search_features(parsed, frozen["appearance"]) == frozen


def test_leased_gallery_and_photo_use_one_encoder(candidate, monkeypatch):
    key = plan(search_plans._features()).features["appearance"]
    monkeypatch.setenv("ARCHIVE_REID_MODEL", "base")
    site, work, track = uuid4(), uuid4(), uuid4()
    db = MagicMock()
    db.execute.return_value.mappings.return_value.all.return_value = [
        dict(track_id=track, locator="test")
    ]
    monkeypatch.setattr(processing, "_owned_lease", lambda *args: dict(site_id=site))
    monkeypatch.setattr(
        processing, "_stage", lambda *args: dict(fingerprint=key, segment_id=1)
    )
    monkeypatch.setattr(processing.archive, "complete", lambda *args: args[-1](db))
    monkeypatch.setattr(worker, "REID_ENCODER", None)
    monkeypatch.setattr(worker, "processing_device", lambda: "cpu")
    encoder = MagicMock()
    vector = [1.0] + [0.0] * 1279
    encoder.encode.return_value = np.array([vector])
    monkeypatch.setattr(registry, "build", lambda cfg, device: encoder)
    data = registry.STORE / candidate / "visual.npz"
    monkeypatch.setattr(worker, "media_path", lambda *args: data)
    inputs = processing.appearance_inputs(work, db, "worker")
    api = MagicMock()
    api.request.return_value = inputs
    worker.process_appearance(
        api,
        dict(
            work_id=work, site_id=site, lease_owner="worker", attempt=1, fingerprint=key
        ),
    )
    payload = api.request.call_args.args[2]
    assert payload["model_id"] == candidate
    for patch in [
        dict(model_id=None, preprocessing=None),
        dict(model_id=registry.fingerprint(registry.resolve())),
        dict(preprocessing="other"),
    ]:
        with pytest.raises(HTTPException) as err:
            processing.save_appearance(
                work, processing.AppearanceOutput(**dict(payload, **patch)), db
            )
        assert err.value.status_code == 409
    assert (
        processing.save_appearance(work, processing.AppearanceOutput(**payload), db)[
            "vector_count"
        ]
        == 1
    )
    assert db.scalar.call_args_list[0].args[1]["fingerprint"] == candidate

    monkeypatch.setattr(archive_search, "encode_crop", lambda photo: b"crop")
    monkeypatch.setattr(archive_search, "photo_revision", lambda *args: "revision")

    async def query(wrong):
        task = asyncio.create_task(
            archive_search.query_vectors(
                site,
                None,
                {"input_mode": "image"},
                True,
                registry.archive_identity(key),
            )
        )
        await asyncio.sleep(0)
        while not images.pending and not task.done():
            await asyncio.sleep(0.001)
        job = images.claim(True, appearance=True, text_jobs=False)
        assert job["model_id"] == candidate
        reply = worker.appearance_query(job)
        if wrong:
            reply["model_id"] = registry.fingerprint(registry.resolve())
        await images.finish(job["token"], reply)
        return await task

    assert asyncio.run(query(False)) == (None, payload["items"][0][1])
    with pytest.raises(HTTPException) as err:
        asyncio.run(query(True))
    assert err.value.status_code == 409
    data.write_bytes(b"replaced")
    with pytest.raises(ValueError, match="Changed"):
        worker.load_reid_encoder(candidate)

    with pytest.raises(HTTPException) as error:
        processing.appearance_inputs(work, db, "worker")
    assert error.value.status_code == 503


def test_submit_rechecks_saved_registration(candidate, monkeypatch):
    scope = plan(search_plans._features()).model_dump(mode="json")
    db = MagicMock()
    db.execute.return_value.mappings.return_value.one_or_none.return_value = dict(
        scope=scope,
        original_prompt=None,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    monkeypatch.setattr(on_demand, "require_site", lambda *args, **kw: None)
    monkeypatch.setattr(on_demand, "_existing_request", lambda *args: None)
    monkeypatch.setenv("ARCHIVE_REID_MODEL", "base")
    (registry.STORE / candidate / "model.json").unlink()
    with pytest.raises(HTTPException) as error:
        on_demand.submit_plan(uuid4(), uuid4(), db, "resume")
    assert error.value.status_code == 409
    db.commit.assert_not_called()


def test_incomplete_gallery_rejected(candidate):
    db = MagicMock()
    db.execute.return_value.all.return_value = [("track1", "vector")]
    identity = registry.archive_identity(search_plans._features()["appearance"])
    with pytest.raises(HTTPException) as error:
        archive_search.hydrate(
            db,
            uuid4(),
            [{"track_id": "track1"}, {"track_id": "track2"}],
            identity,
            True,
            False,
        )
    assert error.value.status_code == 409
    params = db.execute.call_args.args[1]
    assert params["model"] == candidate
    assert params["preprocessing"] == identity[1]
