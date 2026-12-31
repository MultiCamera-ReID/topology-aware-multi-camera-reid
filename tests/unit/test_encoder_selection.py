"""Model selection, evidence integrity and optional checkpoint rehearsal."""

import json
import os

import numpy as np
import pytest
from app.pipeline.reuse import TABLES, check_parent, crop_digest
from app.reid import registry as reg


def test_model_ids(monkeypatch, tmp_path):
    monkeypatch.setattr(reg, "STORE", tmp_path)
    cfg = reg.resolve()
    assert reg.resolve(reg.fingerprint(cfg)) == cfg
    with pytest.raises(ValueError):
        reg.resolve("../escape")
    folder = tmp_path / ("a" * 64)
    folder.mkdir()
    (folder / "model.json").write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        reg.resolve(folder.name)


def test_changed_evidence(tmp_path):
    source = tmp_path / "source"
    run = tmp_path / "run"
    for folder in (source, run):
        folder.mkdir()
        for name in TABLES:
            (folder / name).write_text("")
        (folder / "observations.jsonl").write_text('{"path":"image"}')
        (folder / "image").write_bytes(b"original")
    (source / "manifest.json").write_text('{"encoder":"a"}')
    (run / "manifest.json").write_text(
        json.dumps(
            dict(
                encoder="b",
                reuse=dict(parent_id="id", crops_sha256=crop_digest(source)),
            )
        )
    )
    hashes = {name: reg.digest(source / name) for name in (*TABLES, "manifest.json")}
    check_parent(source, run, hashes, "id")
    (run / "image").write_bytes(b"changed")
    with pytest.raises(ValueError, match="crops"):
        check_parent(source, run, hashes, "id")


@pytest.mark.skipif(
    os.getenv("RUN_ENCODER_REHEARSAL") != "1", reason="requires local CLIP weights"
)
def test_checkpoint_roundtrip(monkeypatch, tmp_path):
    import torch
    from scripts.processing.import_encoder import install

    monkeypatch.setattr(reg, "STORE", tmp_path / "store")
    manifest = tmp_path / "development.csv"
    manifest.write_text("synthetic")
    checkpoint = tmp_path / "test.pt"
    cfg = reg.resolve()
    visual = reg.build(cfg).encoder
    state = visual.state_dict()
    with pytest.raises(ValueError):
        reg.validate_state(visual, {})
    with pytest.raises(ValueError):
        reg.validate_state(visual, dict(state, proj=torch.zeros(1)))
    state["proj"] = -state["proj"]
    expected = state["proj"].cpu().numpy()
    torch.save(
        dict(
            visual=state,
            meta=dict(
                model=cfg,
                manifest=reg.digest(manifest),
                script="a" * 64,
                stage1="b" * 64,
            ),
            epoch=5,
            metrics=dict(epoch=5, mAP=0.0),
        ),
        checkpoint,
    )
    del visual, state
    with pytest.raises(ValueError, match="checksum"):
        install(checkpoint, "0" * 64, manifest)
    mid = install(checkpoint, reg.digest(checkpoint), manifest)
    assert mid != reg.fingerprint(cfg)
    assert np.array_equal(
        reg.build(reg.resolve(mid)).encoder.proj.detach().cpu().numpy(), expected
    )
    assert reg.resolve() == cfg
    (reg.STORE / mid / "visual.npz").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Changed"):
        reg.build(reg.resolve(mid))


def test_stale_archive_registration(monkeypatch, tmp_path):
    monkeypatch.setattr(reg, "STORE", tmp_path)
    monkeypatch.delenv("ARCHIVE_REID_MODEL", raising=False)
    base = reg.archive_model()
    assert "training" not in base
    with pytest.raises(ValueError):
        reg.archive_identity(f"stage2:{reg.fingerprint(base)}:{'a' * 64}")
    data = tmp_path / "visual.npz"
    data.write_bytes(b"original")
    cfg = reg.tuned_config(base, dict(kind="stage2", archive_sha256=reg.digest(data)))
    mid = reg.fingerprint(cfg)
    folder = tmp_path / mid
    folder.mkdir()
    data = data.rename(folder / data.name)
    (folder / "model.json").write_text(json.dumps(cfg))
    monkeypatch.setenv("ARCHIVE_REID_MODEL", mid)
    assert reg.archive_model() == cfg
    data.write_bytes(b"replaced weights")
    with pytest.raises(ValueError, match="Changed"):
        reg.archive_model()
    data.unlink()
    with pytest.raises(ValueError):
        reg.archive_identity(f"stage2:{mid}:{'a' * 64}")
    assert reg.archive_identity("app-v1")[0] == reg.fingerprint(base)
