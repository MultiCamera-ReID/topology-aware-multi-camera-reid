"""Keep original SCOUT annotations locally. Follow with verify_expanded_metadata."""

import json
import shutil
from pathlib import Path

from scripts.data.preserve_scout import ROOT, digest, preserve

SRC = Path("G:/SCOUT_DATASET/scout")
DST = Path.home() / "SCOUT_local"
ARCH = DST / "preservation"
inventory = ROOT / "artifacts/scout/inventory.json"
INV = json.loads(
    (inventory if inventory.exists() else ARCH / "scout/inventory.json").read_bytes()
)


def main():
    ARCH.mkdir(exist_ok=True, parents=True)
    if shutil.disk_usage(DST).free < 10 * 1024**3:
        raise OSError("Low space")
    for seq, meta in INV.items():
        for cam, info in meta["cameras"].items():
            rel = Path("annotations/mot_format") / seq / (cam + ".txt")
            preserve(SRC / rel, DST / rel)
            if digest(DST / rel) != info["mot_sha256"]:
                raise ValueError(rel)
    print("All MOT labels verified", flush=True)
    for part in ["timestamps", "annotations/raw", "annotations/coco_format"]:
        for p in (SRC / part).rglob("*"):
            if p.is_file():
                preserve(p, DST / p.relative_to(SRC))
                print("VERIFIED", p.name, flush=True)
    for name in ["gpu-kit", "scout"]:
        base = ROOT / "artifacts" / name
        for p in base.iterdir():
            if p.is_file() and (name == "gpu-kit" or p.suffix in [".csv", ".json"]):
                preserve(p, ARCH / name / p.name)
    print("Verified kit and original split manifests", flush=True)


if __name__ == "__main__":
    main()
