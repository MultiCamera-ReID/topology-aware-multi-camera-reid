"""CPU inference subprocess for private SCOUT epoch 5 replay."""

import argparse
import time
from pathlib import Path

import numpy as np
from app.datasets.scout import ScoutDevelopment
from app.reid import registry

PRIMARY = "e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38"


def validation(root):
    if registry.digest(root / "development.csv") != PRIMARY:
        raise ValueError("Expected the primary SCOUT manifest")
    dataset = ScoutDevelopment(root, validation_only=True)
    if (len(dataset.query), len(dataset.gallery), len(dataset.label_map)) != (
        187,
        374,
        301,
    ):
        raise ValueError("Unexpected SCOUT split")
    return dataset


def check_checkpoint(state, labels):
    if set(state) != {"visual", "meta", "metrics", "epoch"}:
        raise ValueError("Expected best_visual.pt")
    meta = state["meta"]
    if (
        state["epoch"] != 5
        or state["metrics"]["epoch"] != 5
        or meta["model"] != registry.resolve()
        or meta["manifest"] != PRIMARY
        or meta["label_map"] != labels
        or meta["batch"] != 8
        or meta["seed"] != 42
    ):
        raise ValueError("Unexpected epoch 5 metadata")


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--registered")
    args = parser.parse_args()
    torch.set_num_threads(min(6, torch.get_num_threads()))
    dataset = validation(args.data)
    paths = [r[0] for r in dataset.query + dataset.gallery]
    registry.STORE = args.output / "registry"
    if args.registered:
        cfg = registry.resolve(args.registered)
        if cfg.get("training", {}).get("checkpoint_sha256") != args.sha256:
            raise ValueError("Registry checkpoint mismatch")
        encoder = registry.build(cfg, device="cpu")
        modes = ["registered"]
    else:
        if not args.checkpoint or registry.digest(args.checkpoint) != args.sha256:
            raise ValueError("Checkpoint checksum mismatch")
        state = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        check_checkpoint(state, dataset.label_map)
        encoder = registry.build(registry.resolve(), device="cpu")
        modes = ["frozen", "direct"]
    for mode in modes:
        if mode == "direct":
            registry.validate_state(encoder.encoder, state["visual"])
        start = time.monotonic()
        batches = []
        for i in range(0, len(paths), 16):
            batches.append(encoder.encode(paths[i : i + 16]))
            if i % 128 == 0:
                print(mode, i + len(batches[-1]), "of", len(paths), flush=True)
        np.save(
            args.output / f"{mode}.npy", np.concatenate(batches), allow_pickle=False
        )
        print(mode, "seconds", round(time.monotonic() - start, 2), flush=True)


if __name__ == "__main__":
    main()
