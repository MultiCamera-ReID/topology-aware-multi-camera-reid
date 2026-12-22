"""Recompute descriptors in an independent job directory using selected PNGs."""

import argparse
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from app.pipeline.reuse import TABLES, crop_digest
from app.pipeline.verify import lines, verify
from app.reid.descriptor import aggregate
from app.reid.registry import build, resolve


def reencode(source, target, parent_id, model_id):
    cfg = resolve(model_id)
    verify(source)
    manifest = json.loads((source / "manifest.json").read_bytes())
    target.mkdir(parents=True, exist_ok=False)
    (target / "crops").mkdir()
    for name in TABLES:
        shutil.copyfile(source / name, target / name)
    obs = []
    for row in lines(target / "observations.jsonl"):
        path = target / row["path"]
        shutil.copyfile(source / row["path"], path)
        obs.append(SimpleNamespace(path=path, key=row["key"]))
    manifest.update(
        encoder=cfg, reuse=dict(parent_id=parent_id, crops_sha256=crop_digest(target))
    )
    keys, matrix = aggregate(
        obs,
        build(cfg) if obs else None,
        manifest["config"]["selection"]["batch"],
        cfg["embedding_dimension"],
    )
    np.savez(
        target / "descriptors.npz",
        keys=np.array(keys, dtype=str),
        vectors=matrix,
        model=json.dumps(cfg, sort_keys=True),
    )
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2))
    verify(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("parent_id")
    parser.add_argument("model_id")
    args = parser.parse_args()
    reencode(**vars(args))
