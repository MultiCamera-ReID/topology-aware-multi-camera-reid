"""Check both training loaders and validation without loading model weights."""

import argparse
import subprocess
import sys
from pathlib import Path

import torch
import yaml


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--reference", type=Path, default=Path("artifacts/clip_reference")
    )
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument(
        "--frozen-weights", type=Path, help="Optional local ViT-B-16.pt"
    )
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[2]
    revision = yaml.safe_load((project / "configs/models.yaml").read_text())["reid"][
        "upstream_revision"
    ]
    head = subprocess.check_output(
        ["git", "-C", str(args.reference), "rev-parse", "HEAD"], text=True
    ).strip()
    if head != revision:
        raise ValueError("Reference revision differs from model configuration")
    sys.path[:0] = [str(args.reference.resolve()), str(project)]
    from app.datasets.scout import register
    from config import cfg
    from datasets.make_dataloader_clipreid import make_dataloader

    register()
    # The upstream template has a commented-out DATASETS block that parses as null.
    from yacs.config import CfgNode

    template = args.reference / "configs/person/vit_clipreid.yml"
    options = yaml.safe_load(template.read_text())
    options["DATASETS"] = {}
    cfg.merge_from_other_cfg(CfgNode(options))
    cfg.DATASETS.NAMES = "scout"
    cfg.DATASETS.ROOT_DIR = str(args.data.resolve())
    cfg.DATALOADER.NUM_WORKERS = 0
    cfg.SOLVER.STAGE1.IMS_PER_BATCH = 16
    cfg.SOLVER.STAGE2.IMS_PER_BATCH = 16
    cfg.TEST.IMS_PER_BATCH = 16
    cfg.freeze()
    s2, s1, val, nq, classes, cams, _ = make_dataloader(cfg)
    print("queries, classes, cameras:", nq, classes, cams)
    for name, loader in [("stage1", s1), ("stage2", s2), ("validation", val)]:
        batch = next(iter(loader))
        images = batch[0]
        if images.shape != (16, 3, 256, 128) or not torch.isfinite(images).all():
            raise ValueError(name)
        if (
            name == "stage2"
            and sorted(batch[1].unique(return_counts=True)[1].tolist()) != [4] * 4
        ):
            raise ValueError("Unbalanced stage 2 batch")
        print(name, images.shape)

    if args.frozen_weights:
        frozen(args, val, nq, revision)


@torch.inference_mode()
def frozen(args, loader, nq, revision):
    import hashlib
    import json

    import torch.nn.functional as F
    from app.reid.metrics import retrieval
    from model.clip import clip

    with args.frozen_weights.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != clip._MODELS["ViT-B-16"].split("/")[-2]:
        raise ValueError("Unexpected CLIP checkpoint checksum")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    weights = torch.jit.load(str(args.frozen_weights), map_location="cpu").state_dict()
    encoder = clip.build_model(weights, 16, 8, 16).visual.float().eval().to(device)
    features = []
    for batch in loader:
        _, last, proj = encoder(batch[0].to(device))
        descriptor = torch.cat([last[:, 0], proj[:, 0]], dim=1)
        features.append(F.normalize(descriptor).cpu())
    matrix = torch.cat(features)
    scores = (matrix[:nq] @ matrix[nq:].T).numpy()
    records = loader.dataset.dataset
    result = retrieval(scores, records[:nq], records[nq:])
    rankings = []
    for row, query in zip(scores, records[:nq], strict=True):
        eligible = [i for i, g in enumerate(records[nq:]) if g[2] != query[2]]
        order = sorted(eligible, key=lambda i: -row[i])
        rankings.append(
            dict(
                query=Path(query[0]).name,
                gallery=[(Path(records[nq + i][0]).name, float(row[i])) for i in order],
            )
        )
    (args.data / "frozen_rankings.json").write_text(json.dumps(rankings))
    result.update(
        revision=revision,
        weights=digest,
        device=device,
        dimension=matrix.shape[1],
        manifest=hashlib.sha256(
            (args.data / "development.csv").read_bytes()
        ).hexdigest(),
    )
    (args.data / "pilot_frozen.json").write_text(json.dumps(result, indent=2))
    print(result)


if __name__ == "__main__":
    main()
