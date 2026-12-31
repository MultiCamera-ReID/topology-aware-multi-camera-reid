"""Synthetic checks for the offline epoch 5 replay. No private data needed."""

import numpy as np
import pytest
from app.reid import registry
from scripts.evaluation._epoch5_inference import PRIMARY, check_checkpoint, validation
from scripts.evaluation.replay_epoch5 import check_result, score


def test_rankings_filter_cameras_and_both_sides_of_sensitivity():
    q = [("a", 1, 0, 0), ("b", 2, 1, 0)]
    g = [("c", 2, 0, 0), ("d", 1, 1, 0), ("e", 2, 2, 0)]
    x = np.zeros((5, 1280))
    x[:, 0] = 1
    metrics, ranks = score(x, q, g)
    assert ranks == {"0": [1, 2], "1": [0, 2]}
    assert metrics["mAP"] == 1
    reduced, ranks = score(x, q, g, {2})
    assert ranks == {"0": [1]}
    assert reduced["gallery"] == reduced["queries"] == 1
    with pytest.raises(ValueError, match="positive"):
        score(x[:3], q, g[:1])


@pytest.mark.parametrize("bad", [np.nan, np.inf, 0.0, 2.0])
def test_invalid_descriptor(bad):
    x = np.zeros((2, 1280))
    x[:, 0] = bad
    with pytest.raises(ValueError, match="matrix|unit"):
        score(x, [("a", 1, 0, 0)], [("b", 1, 1, 0)])


def test_checkpoint_and_manifest_gate(tmp_path):
    (tmp_path / "development.csv").write_text("wrong")
    with pytest.raises(ValueError, match="manifest"):
        validation(tmp_path)
    state = dict(
        visual={},
        epoch=5,
        metrics={"epoch": 5},
        meta=dict(
            model=registry.resolve(),
            manifest=PRIMARY,
            label_map={100: 0},
            batch=8,
            seed=42,
        ),
    )
    check_checkpoint(state, {100: 0})
    with pytest.raises(ValueError, match="metadata"):
        check_checkpoint(state, {101: 0})
    with pytest.raises(ValueError, match="metadata"):
        check_checkpoint(dict(state, epoch=30), {100: 0})
    with pytest.raises(ValueError, match="best_visual"):
        check_checkpoint(dict(state, optimizer={}), {100: 0})


def test_locked_targets():
    result = dict(
        queries=187, gallery=374, identities=42, rank_1=182 / 187, mAP=0.902596
    )
    check_result("direct", result)
    with pytest.raises(ValueError, match="locked"):
        check_result("registered", dict(result, mAP=0.9025))
    with pytest.raises(ValueError, match="locked"):
        check_result("frozen", result)


def test_bad_imports_leave_store_empty(tmp_path, monkeypatch):
    from types import SimpleNamespace

    torch = pytest.importorskip("torch")
    from scripts.processing.import_encoder import install

    store = tmp_path / "registry"
    monkeypatch.setattr(registry, "STORE", store)
    module = torch.nn.Linear(2, 2)
    monkeypatch.setattr(registry, "build", lambda cfg: SimpleNamespace(encoder=module))
    manifest = tmp_path / "development.csv"
    manifest.write_text("primary")
    path = tmp_path / "best_visual.pt"
    state = dict(
        epoch=5,
        metrics=dict(epoch=5, mAP=0.9),
        visual=module.state_dict(),
        meta=dict(
            model=registry.resolve(),
            manifest=registry.digest(manifest),
            stage1="a" * 64,
            script="b" * 64,
        ),
    )
    torch.save(state, path)
    with pytest.raises(ValueError, match="checksum"):
        install(path, "0" * 64, manifest)
    manifest.write_text("pilot")
    with pytest.raises(ValueError, match="matching"):
        install(path, registry.digest(path), manifest)
    manifest.write_text("primary")
    torch.save(dict(state, optimizer={}), path)
    with pytest.raises(ValueError, match="matching"):
        install(path, registry.digest(path), manifest)
    for bad in [torch.zeros(1), torch.full((2, 2), float("nan"))]:
        torch.save(dict(state, visual=dict(state["visual"], weight=bad)), path)
        with pytest.raises(ValueError, match="Incompatible visual"):
            install(path, registry.digest(path), manifest)
    assert not store.exists()


def test_reload_rejects_changed_vectors_even_when_scores_match(tmp_path, monkeypatch):
    from types import SimpleNamespace

    pytest.importorskip("torch")
    from scripts.evaluation import replay_epoch5 as replay

    original_store = registry.STORE
    dataset = SimpleNamespace(query=[("a", 1, 0, 0), ("b", 2, 1, 0)])
    monkeypatch.setattr(replay, "validation", lambda root: dataset)
    monkeypatch.setattr(replay, "measure", lambda *args: {"locked": {}})
    monkeypatch.setattr(registry, "resolve", lambda mid: {"training": {}})
    monkeypatch.setattr(replay, "install", lambda *args: "id")
    monkeypatch.setattr(replay, "infer", lambda *args: None)
    for mode in ("direct", "registered"):
        for suffix in (".npy", "-metrics.json", "-rankings.json"):
            (tmp_path / (mode + suffix)).write_bytes(b"same")
    (tmp_path / "registered.npy").write_bytes(b"different")
    with pytest.raises(ValueError, match="Reload differs"):
        replay.verify_registry(
            tmp_path, tmp_path, tmp_path / "model.pt", "a" * 64, {1, 2}
        )
    assert not (tmp_path / "reload.json").exists()
    assert registry.STORE == original_store
