"""Content-addressed visual encoders. Only the offline importer reads PyTorch files."""

import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.reid.encoder import FrozenEncoder, model_config

STORE = Path("artifacts/encoders")
SHA = re.compile("[0-9a-f]{64}")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def resolve(model_id=None):
    base = model_config()
    if model_id is None or model_id == fingerprint(base):
        return base
    if not SHA.fullmatch(model_id):
        raise ValueError("Invalid encoder ID")
    folder = STORE / model_id
    cfg = json.loads((folder / "model.json").read_bytes())
    if (
        not isinstance(cfg, dict)
        or fingerprint(cfg) != model_id
        or cfg.get("training", {}).get("kind") != "stage2"
        or cfg != tuned_config(base, cfg["training"])
        or not (folder / "visual.npz").is_file()
    ):
        raise ValueError("Invalid encoder registration")
    return cfg


def tuned_config(base, training):
    return dict(
        base, version="stage2-v1", descriptor="stage2-cls-proj-v1", training=training
    )


@lru_cache(maxsize=16)
def _archive_digest(path, signature):
    return digest(path)


def verified_model(model_id):
    """Recheck registration even when the worker already has a loaded encoder."""
    try:
        cfg = resolve(model_id)
        if "training" in cfg:
            path = STORE / model_id / "visual.npz"
            stat = path.stat()
            signature = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
            if _archive_digest(path, signature) != cfg["training"].get(
                "archive_sha256"
            ):
                raise ValueError("Changed visual weights")
        return cfg
    except (OSError, AttributeError, TypeError) as exc:
        raise ValueError("Encoder registration unavailable or invalid") from exc


def archive_model():
    """Resolve the installation default when creating a new archive plan."""
    value = os.getenv("ARCHIVE_REID_MODEL", "base").strip()
    return verified_model(None if value == "base" else value)


def appearance_preprocessing(tuned):
    return "clip-reid-stage2-cls-proj-v1" if tuned else "clip-reid-frozen-cls-proj-v1"


def archive_identity(feature):
    """Keep legacy frozen work keys valid and pin new tuned work to its encoder."""
    if feature.startswith("stage2:") or feature == "stage2":
        _, model_id, tracking = feature.split(":")
        if not SHA.fullmatch(model_id) or not SHA.fullmatch(tracking):
            raise ValueError("Invalid stage2 work fingerprint")
        if "training" not in verified_model(model_id):
            raise ValueError("Expected a Stage 2 encoder")
        return model_id, appearance_preprocessing(True)
    return fingerprint(resolve()), appearance_preprocessing(False)


def validate_state(module, state):
    expected = module.state_dict()
    if state.keys() != expected.keys():
        raise ValueError("Missing or unexpected visual parameters")
    for key, target in expected.items():
        value = state[key]
        if (
            value.shape != target.shape
            or value.dtype != target.dtype
            or not np.isfinite(value.detach().cpu().numpy()).all()
        ):
            raise ValueError(f"Incompatible visual parameter {key}")
    module.load_state_dict(state, strict=True)


def build(
    cfg,
    reference=Path("artifacts/clip_reference"),
    models=Path("models"),
    *,
    device=None,
):
    encoder = FrozenEncoder(reference, models / cfg["weights_path"], device=device)
    if "training" in cfg:
        import torch

        archive = STORE / fingerprint(cfg) / "visual.npz"
        if digest(archive) != cfg["training"]["archive_sha256"]:
            raise ValueError("Changed visual weights")
        with np.load(archive, allow_pickle=False) as arrays:
            validate_state(
                encoder.encoder, {k: torch.from_numpy(arrays[k]) for k in arrays.files}
            )
    return encoder
