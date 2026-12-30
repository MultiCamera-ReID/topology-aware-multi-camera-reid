"""SCOUT CLIP-ReID image tuning. Default mode uses synthetic data only."""

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
import yaml
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.datasets.scout import ScoutDevelopment, register  # noqa: E402
from app.reid.metrics import retrieval  # noqa: E402
from scripts.training.learn_prompts import digest, save  # noqa: E402


def seed(value):
    random.seed(value)
    np.random.seed(value)
    torch.manual_seed(value)


def triplet(feature, y):
    same = y[:, None] == y[None, :]
    dist = torch.cdist(feature, feature)
    positive = dist.masked_fill(~same, -torch.inf).max(1).values
    negative = dist.masked_fill(same, torch.inf).min(1).values
    return F.relu(positive - negative + 0.3).mean()


def heads(classes):
    return nn.ModuleList(
        nn.Sequential(nn.BatchNorm1d(width), nn.Linear(width, classes, bias=False))
        for width in (768, 512)
    )


def objective(outputs, classifiers, prototypes, y):
    features = [x[:, 0].float() for x in outputs]

    def ce(logits):
        return F.cross_entropy(logits, y, label_smoothing=0.1)

    identity = sum(
        ce(head(f)) for head, f in zip(classifiers, features[1:], strict=True)
    )
    return (
        0.25 * identity
        + sum(triplet(f, y) for f in features)
        + ce(features[-1] @ prototypes.T)
    )


@torch.no_grad()
def encode_text(model, ctx, batch):
    from model.clip import clip
    from model.make_model_clipreid import TextEncoder

    encoder = TextEncoder(model).eval()
    tokens = clip.tokenize("A photo of a X X X X person.").to(ctx.device)
    template = model.token_embedding(tokens)
    parts = []
    for part in ctx.split(batch):
        prompts = template.expand(len(part), -1, -1).clone()
        prompts[:, 5:9] = part
        parts.append(encoder(prompts, tokens.expand(len(part), -1)))
    return torch.cat(parts).float()


@torch.no_grad()
def validate(visual, loader, nq, device):
    visual.eval()
    rows = []
    for x, *_ in loader:
        _, last, proj = visual(x.to(device))
        rows.append(F.normalize(torch.cat([last[:, 0], proj[:, 0]], dim=1)).cpu())
    matrix = torch.cat(rows)
    records = loader.dataset.dataset
    return retrieval((matrix[:nq] @ matrix[nq:].T).numpy(), records[:nq], records[nq:])


def loaders(ref, data, batch):
    from config import cfg
    from datasets.make_dataloader_clipreid import make_dataloader
    from yacs.config import CfgNode

    register()
    options = yaml.safe_load((ref / "configs/person/vit_clipreid.yml").read_text())
    options["DATASETS"] = {}
    cfg.merge_from_other_cfg(CfgNode(options))
    cfg.DATASETS.NAMES = "scout"
    cfg.DATASETS.ROOT_DIR = str(data)
    cfg.DATALOADER.NUM_WORKERS = 0
    cfg.SOLVER.STAGE2.IMS_PER_BATCH = batch
    cfg.TEST.IMS_PER_BATCH = batch
    cfg.freeze()
    return make_dataloader(cfg)


def train(batch):
    if not torch.cuda.is_available():
        raise RuntimeError("Full training requires CUDA")
    data = ROOT / "artifacts/scout"
    ref = ROOT / "artifacts/clip_reference"
    weights = ROOT / "models/ViT-B-16.pt"
    cfg = yaml.safe_load((ROOT / "configs/models.yaml").read_text())["reid"]
    revision = subprocess.check_output(
        ["git", "-C", str(ref), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != cfg["upstream_revision"] or digest(weights) != cfg["weights_sha256"]:
        raise ValueError("Reference or base model mismatch")
    sys.path.insert(0, str(ref))
    from model.clip import clip

    dataset = ScoutDevelopment(data)
    checkpoint = data / "stage1/latest.pt"
    stage1 = torch.load(checkpoint, map_location="cpu", weights_only=True)
    prompt = stage1["prompt_learner.cls_ctx"]
    expected = dict(
        train=True,
        manifest=digest(data / "development.csv"),
        weights=digest(weights),
        reference=revision,
        label_map=dataset.label_map,
        script=digest(ROOT / "scripts/training/learn_prompts.py"),
    )
    if (
        stage1["epoch"] != 120
        or any(stage1["meta"].get(k) != v for k, v in expected.items())
        or prompt.shape != (301, 4, 512)
        or not torch.isfinite(prompt).all()
    ):
        raise ValueError("Expected completed Stage 1 from this exact dataset and code")
    train_loader, _, validation, nq, classes, _, _ = loaders(ref, data, batch)
    if (classes, nq, len(dataset.gallery)) != (301, 187, 374):
        raise ValueError("Unexpected class or validation counts")
    model = clip.build_model(
        torch.jit.load(str(weights), map_location="cpu").state_dict(), 16, 8, 16
    )
    model = model.float().eval().requires_grad_(False).cuda()
    prototypes = encode_text(model, prompt.cuda(), batch)
    if not torch.isfinite(prototypes).all():
        raise ValueError("Invalid text embeddings")
    visual = model.visual.requires_grad_(True)
    del model
    classifiers = heads(classes).cuda()
    params = list(visual.parameters()) + list(classifiers.parameters())
    optimizer = torch.optim.Adam(params, lr=5e-6, weight_decay=1e-4)
    meta = dict(
        stage1=digest(checkpoint),
        script=digest(Path(__file__)),
        batch=batch,
        seed=42,
        model=cfg,
        manifest=expected["manifest"],
        label_map=dataset.label_map,
    )
    folder = data / "stage2"
    folder.mkdir(exist_ok=True)
    latest = folder / "latest.pt"
    best = folder / "best_visual.pt"
    start = 0
    history = []
    best_map = -1.0
    if latest.exists():
        state = torch.load(latest, map_location="cpu", weights_only=True)
        if state["meta"] != meta:
            raise ValueError("Incompatible resume. Use an empty stage2 directory.")
        visual.load_state_dict(state["visual"])
        classifiers.load_state_dict(state["heads"])
        optimizer.load_state_dict(state["optimizer"])
        start = state["epoch"]
        history = state["history"]
        best_map = max((r["mAP"] for r in history if "mAP" in r), default=-1.0)
        del state
    for epoch in range(start + 1, 61):
        seed(42 + epoch)
        visual.train()
        classifiers.train()
        lr = 5e-6 * min(1.0, epoch / 10) * 0.1 ** sum(epoch > k for k in (30, 50))
        for group in optimizer.param_groups:
            group["lr"] = lr
        losses = []
        for x, y, *_ in train_loader:
            optimizer.zero_grad(set_to_none=True)
            loss = objective(visual(x.cuda()), classifiers, prototypes, y.cuda())
            if not torch.isfinite(loss):
                raise ValueError("Nonfinite Stage 2 loss")
            loss.backward()
            nn.utils.clip_grad_norm_(params, 1.0, error_if_nonfinite=True)
            optimizer.step()
            losses.append(loss.item())
        result = dict(epoch=epoch, loss=sum(losses) / len(losses), lr=lr)
        if epoch % 5 == 0:
            result.update(validate(visual, validation, nq, "cuda"))
            if result["mAP"] > best_map:
                best_map = result["mAP"]
                save(
                    dict(
                        meta=meta,
                        epoch=epoch,
                        metrics=result,
                        visual=visual.state_dict(),
                    ),
                    best,
                )
        history.append(result)
        save(
            dict(
                meta=meta,
                epoch=epoch,
                visual=visual.state_dict(),
                heads=classifiers.state_dict(),
                optimizer=optimizer.state_dict(),
                history=history,
            ),
            latest,
        )
        (folder / "history.json").write_text(
            json.dumps(history, indent=2, allow_nan=False)
        )
        print(result, flush=True)
    selected = torch.load(best, map_location="cpu", weights_only=True)
    if selected["meta"] != meta or selected["metrics"]["mAP"] != best_map:
        raise ValueError("Best checkpoint does not match run")
    visual.load_state_dict(selected["visual"], strict=True)
    report = validate(visual, validation, nq, "cuda")
    if abs(report["mAP"] - best_map) > 1e-5:
        raise ValueError("Reload score mismatch")
    report.update(
        epoch=selected["epoch"],
        sha256=digest(best),
        peak_reserved_gib=torch.cuda.max_memory_reserved() / 2**30,
    )
    (folder / "reload.json").write_text(json.dumps(report, indent=2))
    print("Reload verified", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train", action="store_true")
    parser.add_argument("--batch", type=int, choices=(8, 16), default=16)
    args = parser.parse_args()
    seed(42)
    if args.train:
        train(args.batch)
    else:
        y = torch.arange(2).repeat_interleave(4)
        features = [torch.randn(8, 1, d, requires_grad=True) for d in (768, 768, 512)]
        loss = objective(features, heads(2), torch.randn(2, 512), y)
        loss.backward()
        if not all(torch.isfinite(x.grad).all() for x in features):
            raise ValueError("Nonfinite synthetic gradient")
        print("Synthetic Stage 2 backward OK")
