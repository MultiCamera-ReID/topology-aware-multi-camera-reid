"""Import a trusted Stage 2 best_visual.pt for inference."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from app.reid import registry as reg


def install(path, sha256, manifest):
    import torch

    if reg.digest(path) != sha256:
        raise ValueError("Checkpoint checksum mismatch")
    data = torch.load(path, map_location="cpu", weights_only=True)
    base = reg.resolve()
    meta = data.get("meta", {})
    epoch = data.get("epoch")
    metrics = data.get("metrics", {})
    if (
        set(data) != {"visual", "meta", "epoch", "metrics"}
        or meta.get("model") != base
        or meta.get("manifest") != reg.digest(manifest)
        or not reg.SHA.fullmatch(meta.get("stage1", ""))
        or not reg.SHA.fullmatch(meta.get("script", ""))
        or not isinstance(epoch, int)
        or epoch not in range(5, 61, 5)
        or metrics.get("epoch") != epoch
        or not 0 <= metrics.get("mAP", -1) <= 1
    ):
        raise ValueError("Expected matching SCOUT Stage 2 best_visual.pt")
    visual = reg.build(base).encoder
    reg.validate_state(visual, data["visual"])
    reg.STORE.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=reg.STORE) as temp:
        folder = Path(temp)
        archive = folder / "visual.npz"
        np.savez(archive, **{k: v.detach().numpy() for k, v in data["visual"].items()})
        training = dict(
            kind="stage2",
            epoch=epoch,
            checkpoint_sha256=sha256,
            archive_sha256=reg.digest(archive),
            manifest=meta["manifest"],
            stage1=meta["stage1"],
            script=meta["script"],
        )
        cfg = reg.tuned_config(base, training)
        mid = reg.fingerprint(cfg)
        target = reg.STORE / mid
        (folder / "model.json").write_text(json.dumps(cfg, indent=2))
        if target.exists():
            if (
                reg.resolve(mid) != cfg
                or reg.digest(target / "visual.npz") != training["archive_sha256"]
            ):
                raise ValueError("Conflicting installation")
        else:
            folder.rename(target)
    return mid


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--manifest", type=Path, default=Path("artifacts/scout/development.csv")
    )
    args = parser.parse_args()
    print(install(args.checkpoint, args.sha256, args.manifest))
