"""Reproduce SCOUT epoch 5 on CPU, with a fresh private registry and no services."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from app.reid import registry
from app.reid.metrics import retrieval
from scripts.evaluation._epoch5_inference import PRIMARY, validation
from scripts.processing.import_encoder import install


def score(vectors, query, gallery, exclude=frozenset()):
    if (
        vectors.shape != (len(query) + len(gallery), 1280)
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Invalid appearance matrix")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5, rtol=0):
        raise ValueError("Expected unit vectors")
    qi = [i for i, r in enumerate(query) if r[1] not in exclude]
    gi = [i for i, r in enumerate(gallery) if r[1] not in exclude]
    q, g = [query[i] for i in qi], [gallery[i] for i in gi]
    scores = vectors[qi] @ vectors[len(query) :][gi].T
    result = retrieval(scores, q, g)
    result.update(gallery=len(g), identities=len({r[1] for r in q}))
    # Indices always refer to the unfiltered ScoutDevelopment order.
    ranks = {
        str(idx): [
            gi[j] for j in np.argsort(-row, kind="stable") if g[j][2] != query[idx][2]
        ]
        for idx, row in zip(qi, scores, strict=True)
    }
    return result, ranks


def check_result(mode, result):
    expected = (
        (76, 0.25019633726649537) if mode == "frozen" else (182, 0.9025963525350015)
    )
    if (
        result["queries"] != 187
        or result["gallery"] != 374
        or result["identities"] != 42
        or result["rank_1"] != expected[0] / 187
        or not abs(result["mAP"] - expected[1]) <= 1e-5
    ):
        raise ValueError(f"{mode} differs from the locked validation result: {result}")


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def measure(output, dataset, mode, excluded):
    vectors = np.load(output / f"{mode}.npy", allow_pickle=False)
    metrics, rankings = {}, {}
    for name, ids in [("locked", set()), ("sensitivity", excluded)]:
        metrics[name], rankings[name] = score(
            vectors, dataset.query, dataset.gallery, ids
        )
    save(output / f"{mode}-metrics.json", metrics)
    save(output / f"{mode}-rankings.json", rankings)
    print(mode, metrics, flush=True)
    check_result(mode, metrics["locked"])
    return metrics


def verify_registry(data, output, checkpoint, sha256, excluded):
    import torch

    dataset = validation(data)
    if len(excluded) != 2 or not excluded <= {r[1] for r in dataset.query}:
        raise ValueError("Supply the two preselected review identities")
    results = {k: measure(output, dataset, k, excluded) for k in ("frozen", "direct")}
    torch.set_num_threads(min(6, torch.get_num_threads()))
    args = checkpoint, sha256, data / "development.csv"
    with patch.object(registry, "STORE", output / "registry"):
        mid = install(*args)
        if install(*args) != mid:
            raise ValueError("Repeated import changed model ID")
        cfg = registry.resolve(mid)
    infer(data, output, sha256, "--registered", mid)
    results["registered"] = measure(output, dataset, "registered", excluded)
    for suffix in (".npy", "-rankings.json", "-metrics.json"):
        if registry.digest(output / ("direct" + suffix)) != registry.digest(
            output / ("registered" + suffix)
        ):
            raise ValueError(f"Reload differs from direct inference for {suffix}")
    report = dict(
        epoch=5,
        sha256=sha256,
        manifest=PRIMARY,
        model_id=mid,
        training=cfg["training"],
        excluded_ids=sorted(excluded),
        torch=str(torch.__version__),
        device="cpu",
        results=results,
        **results["registered"]["locked"],
    )
    save(output / "reload.json", report)
    print("Verified registry reload", mid)


def infer(data, output, sha256, flag, value):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.evaluation._epoch5_inference",
            str(data),
            str(output),
            "--sha256",
            sha256,
            flag,
            str(value),
        ],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--data", type=Path, default=Path("artifacts/m17a"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--exclude", nargs=2, type=int, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    infer(args.data, args.output, args.sha256, "--checkpoint", args.checkpoint)
    verify_registry(
        args.data, args.output, args.checkpoint, args.sha256, set(args.exclude)
    )


if __name__ == "__main__":
    main()
