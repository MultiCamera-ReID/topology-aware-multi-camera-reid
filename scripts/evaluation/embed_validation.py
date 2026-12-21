"""Build a validation-only cache. No optimizer or training data loader."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from app.datasets.scout import ScoutDevelopment
from app.reid.encoder import FrozenEncoder, model_config


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument(
        "--reference", type=Path, default=Path("artifacts/clip_reference")
    )
    parser.add_argument("--models", type=Path, default=Path("models"))
    args = parser.parse_args()
    dataset = ScoutDevelopment(args.data, validation_only=True)
    paths = [Path(r[0]) for r in dataset.query + dataset.gallery]
    cfg = model_config()
    encoder = FrozenEncoder(args.reference, args.models / cfg["weights_path"])
    start = time.perf_counter()
    vectors = encoder.encode(paths)
    meta = dict(
        model=cfg,
        device=encoder.device,
        seconds=time.perf_counter() - start,
        manifest=hashlib.sha256(
            (args.data / "development.csv").read_bytes()
        ).hexdigest(),
    )
    np.savez(
        args.data / "validation.npz",
        vectors=vectors,
        names=[p.name for p in paths],
        metadata=json.dumps(meta),
    )
    print(vectors.shape, meta)


if __name__ == "__main__":
    main()
