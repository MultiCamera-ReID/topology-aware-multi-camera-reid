"""SCOUT prompt learning with separate CPU smoke and CUDA training outputs."""

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import torch
import yaml
from torch.nn import functional as F
from torch.utils.data import DataLoader
from torchvision import transforms


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save(data, path):
    tmp = path.with_suffix(".tmp")
    torch.save(data, tmp)
    tmp.replace(path)


def objective(features, text, labels):
    mask = labels[:, None].eq(labels[None, :]).float()
    mask = mask / mask.sum(1, keepdim=True)
    logits = features.float() @ text.float().T
    return (
        -(mask * (F.log_softmax(logits, 1) + F.log_softmax(logits.T, 1))).sum(1).mean()
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    parser.add_argument(
        "--reference", type=Path, default=Path("artifacts/clip_reference")
    )
    parser.add_argument("--weights", type=Path, default=Path("models/ViT-B-16.pt"))
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument(
        "--train", action="store_true", help="Run the full CUDA schedule"
    )
    args = parser.parse_args()
    if args.train and not torch.cuda.is_available():
        raise SystemExit("Full schedule requires a CUDA GPU. Run the GPU preflight.")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    root = Path(__file__).resolve().parents[2]
    revision = yaml.safe_load((root / "configs/models.yaml").read_text())["reid"][
        "upstream_revision"
    ]
    if (
        subprocess.check_output(
            ["git", "-C", str(args.reference), "rev-parse", "HEAD"], text=True
        ).strip()
        != revision
    ):
        raise ValueError("Unexpected upstream revision")
    sys.path[:0] = [str(args.reference.resolve()), str(root)]
    from app.datasets.scout import ScoutDevelopment
    from datasets.bases import ImageDataset
    from model.clip import clip
    from model.make_model_clipreid import TextEncoder

    torch.manual_seed(42)
    dataset = ScoutDevelopment(args.data)
    sha = digest(args.weights)
    if sha != clip._MODELS["ViT-B-16"].split("/")[-2]:
        raise ValueError("Unexpected weights")
    manifest = digest(args.data / "development.csv")
    if args.train:
        baseline = json.loads((args.data / "pilot_frozen.json").read_text())
        if (baseline["manifest"], baseline["weights"], baseline["revision"]) != (
            manifest,
            sha,
            revision,
        ):
            raise ValueError("Recompute the baseline for this run")
    batch = args.batch if args.train else 4
    if batch < 2 or batch > len(dataset.train):
        raise ValueError("Invalid batch size")
    run = args.data / ("stage1" if args.train else "smoke")
    run.mkdir(exist_ok=True)
    metadata = dict(
        manifest=manifest,
        weights=sha,
        reference=revision,
        batch=batch,
        label_map=dataset.label_map,
        train=args.train,
        script=digest(Path(__file__)),
    )
    model = clip.build_model(
        torch.jit.load(str(args.weights), map_location="cpu").state_dict(), 16, 8, 16
    )
    model = model.float().eval().requires_grad_(False).to(device)
    encoder = TextEncoder(model)
    tokens = clip.tokenize("A photo of a X X X X person.").to(device)
    template = model.token_embedding(tokens)
    ctx = torch.nn.Parameter(
        torch.randn(dataset.num_train_pids, 4, 512, device=device) * 0.02
    )
    opt = torch.optim.Adam([ctx], lr=0.00035, weight_decay=0.0001)
    records = dataset.train
    if not args.train:
        records = [next(r for r in records if r[1] == i) for i in range(batch)]
    cache = run / "features.pt"
    if not cache.exists():
        transform = transforms.Compose(
            [
                transforms.Resize((256, 128)),
                transforms.ToTensor(),
                transforms.Normalize([0.5] * 3, [0.5] * 3),
            ]
        )
        loader = DataLoader(
            ImageDataset(records, transform), batch_size=batch, shuffle=False
        )
        pooled = []
        with torch.no_grad():
            for images, *_ in loader:
                pooled.append(model.visual(images.to(device))[2][:, 0].cpu())
        save(dict(meta=metadata, features=torch.cat(pooled)), cache)
    cached = torch.load(cache, map_location="cpu", weights_only=True)
    if cached["meta"] != metadata:
        raise ValueError("Stale cache. Use a fresh output directory.")
    features = cached["features"].to(device)
    labels = torch.tensor([r[1] for r in records], device=device)
    checkpoint = run / "latest.pt"
    start = 0
    if checkpoint.exists():
        saved = torch.load(checkpoint, map_location=device, weights_only=True)
        if saved["meta"] != metadata:
            raise ValueError("Incompatible checkpoint")
        with torch.no_grad():
            ctx.copy_(saved["prompt_learner.cls_ctx"])
        opt.load_state_dict(saved["optimizer"])
        start = saved["epoch"]
        print("Resumed", start)
    epochs = 120 if args.train else 8
    for epoch in range(start + 1, epochs + 1):
        lr = 0.00035
        if args.train:
            lr = (
                1e-5 + (lr - 1e-5) * epoch / 5
                if epoch <= 5
                else 1e-6 + (lr - 1e-6) * (1 + math.cos(math.pi * epoch / epochs)) / 2
            )
        opt.param_groups[0]["lr"] = lr
        order = torch.randperm(
            len(records), generator=torch.Generator().manual_seed(42 + epoch)
        )
        losses = []
        for idx in order.split(batch):
            if len(idx) < 2:
                continue
            y = labels[idx]
            prompts = template.expand(len(y), -1, -1).clone()
            prompts[:, 5:9] = ctx[y]
            text = encoder(prompts, tokens)
            loss = objective(features[idx], text, y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            if not torch.isfinite(loss) or not torch.isfinite(ctx.grad).all():
                raise ValueError("Invalid loss or gradient")
            opt.step()
            losses.append(float(loss.detach()))
        state = dict(
            meta=metadata,
            epoch=epoch,
            optimizer=opt.state_dict(),
            loss=sum(losses) / len(losses),
        )
        state["prompt_learner.cls_ctx"] = ctx.detach()
        save(state, checkpoint)
        print(epoch, state["loss"], flush=True)
        with (run / "history.jsonl").open("a") as log:
            print(json.dumps(dict(epoch=epoch, loss=state["loss"], lr=lr)), file=log)
    restored = torch.load(checkpoint, map_location=device, weights_only=True)
    if not torch.equal(restored["prompt_learner.cls_ctx"], ctx):
        raise ValueError("Reload mismatch")
    print("Reload verified", device)
    if device == "cuda":
        print("Peak reserved GiB", torch.cuda.max_memory_reserved() / 2**30)


if __name__ == "__main__":
    main()
