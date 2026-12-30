"""Create an allowlisted private handoff from the verified SCOUT pilot."""

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

DATA = Path("artifacts/scout")
MANIFEST = "57e520a0f09a55b3f7cd3043b5926b549563f76a28e4f69c2ff591008e75fe1c"
PILOT = "5127cf798669621f6fe73c125aa7e57205727b75faa8e600b92711c731733eaf"
WEIGHTS = "5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f"
GUIDE = Path("docs/guides/clipreid_finetuning.md")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check():
    manifest = DATA / "development.csv"
    pilot = DATA / "pilot.csv"
    if digest(manifest) != MANIFEST or digest(pilot) != PILOT:
        raise ValueError("Unexpected pilot version")
    ids = {}
    with pilot.open() as f:
        for r in csv.DictReader(f):
            pid = int(r["pid"])
            frame = int(r["frame"])
            expected = (
                "train"
                if frame < 7800
                else (
                    "validation"
                    if frame < 9600
                    else "test" if frame < 11400 else "faculty"
                )
            )
            if r["split"] != expected or ids.setdefault(pid, expected) != expected:
                raise ValueError("Leaking pilot split")
    if Counter(ids.values()) != dict(train=301, validation=42, test=48, faculty=10):
        raise ValueError("Wrong identity counts")
    groups = defaultdict(list)
    seen = set()
    with manifest.open() as f:
        for row in csv.DictReader(f):
            pid, cam, frame = [int(row[k]) for k in ("pid", "camera", "frame")]
            split = row["split"]
            path = DATA / row["path"]
            if (
                ids[pid] != split
                or split not in ("train", "validation")
                or not 0 <= cam < 8
                or not 0 <= frame < 9600
                or (frame < 7800) != (split == "train")
                or row["path"] != f"pilot_crops/{cam}_{frame}_{pid}.png"
                or digest(path) != row["sha256"]
                or row["sha256"] in seen
            ):
                raise ValueError("Invalid or duplicate crop")
            with Image.open(path) as image:
                image.verify()
            seen.add(row["sha256"])
            groups[split, pid, cam].append(row)
    labels = {
        pid: i
        for i, pid in enumerate(sorted(p for p, s in ids.items() if s == "train"))
    }
    views = defaultdict(set)
    parts = defaultdict(list)
    for (split, pid, cam), rows in sorted(groups.items()):
        if len(rows) != 3:
            raise ValueError("Incomplete view")
        views[pid].add(cam)
        for i, row in enumerate(sorted(rows, key=lambda x: int(x["frame"]))):
            role = "train" if split == "train" else "query" if i == 0 else "gallery"
            parts[role].append(dict(row, label=labels.get(pid, ""), role=role))
    if (
        len(views) != 343
        or min(map(len, views.values())) < 2
        or {k: len(v) for k, v in parts.items()}
        != dict(train=4560, query=187, gallery=374)
    ):
        raise ValueError("Missing cross-camera coverage")
    return parts, labels


def package(output):
    parts, labels = check()
    weights = Path("models/ViT-B-16.pt")
    if digest(weights) != WEIGHTS:
        raise ValueError("Wrong visual model")
    output.mkdir(parents=True, exist_ok=False)
    with ZipFile("artifacts/scout-stage1.zip") as prior:
        notice = prior.read("SCOUT_README.md")
    for name, roles in [
        ("scout-train", ["train"]),
        ("scout-validation", ["query", "gallery"]),
    ]:
        with ZipFile(output / (name + ".zip"), "x") as archive:
            archive.writestr("SCOUT_README.md", notice)
            if name == "scout-train":
                archive.writestr(
                    "artifacts/scout/label_map.json", json.dumps(labels, indent=2)
                )
            for role in roles:
                stream = io.StringIO(newline="")
                writer = csv.DictWriter(stream, fieldnames=list(parts[role][0]))
                writer.writeheader()
                for row in parts[role]:
                    writer.writerow(row)
                    archive.write(DATA / row["path"])
                archive.writestr(f"artifacts/scout/{role}.csv", stream.getvalue())
    with ZipFile(output / "clip-vit-b16.zip", "x") as archive:
        archive.write(weights)
        archive.write("artifacts/CLIP_LICENSE")
    with ZipFile(output / "clipreid-runner.zip", "x") as archive:
        for name in [
            "requirements-training.lock",
            "configs/models.yaml",
            "app/__init__.py",
            "app/datasets/__init__.py",
            "app/datasets/scout.py",
            "app/reid/__init__.py",
            "app/reid/metrics.py",
            "scripts/setup/check_training.py",
            "scripts/training/check_loaders.py",
            "scripts/training/learn_prompts.py",
            "scripts/training/finetune_image_encoder.py",
            "artifacts/clip_reference.bundle",
            DATA / "development.csv",
            DATA / "pilot_frozen.json",
            DATA / "split_verified.json",
            GUIDE,
        ]:
            archive.write(name)
    (output / GUIDE.name).write_bytes(GUIDE.read_bytes())
    files = sorted(output.iterdir())
    for path in files:
        if path.suffix == ".zip":
            with ZipFile(path) as archive:
                if archive.testzip() or len(set(archive.namelist())) != len(
                    archive.namelist()
                ):
                    raise ValueError("Broken archive")
    (output / "SHA256SUMS").write_text(
        "".join(f"{digest(p)}  {p.name}\n" for p in files), newline="\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("artifacts/finetune"))
    package(parser.parse_args().output)
