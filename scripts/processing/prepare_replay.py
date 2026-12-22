"""Prepare private, bounded SCOUT previews and an independent recorded fallback."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.pipeline.verify import lines
from app.ui.replay import overlay
from PIL import Image

BASE = Path("artifacts/runs/phase51_full")
DEST = Path("artifacts/replay")


def prepare(root):
    folder = DEST / "frames"
    folder.mkdir(parents=True, exist_ok=True)
    timestamps = {}
    for row in lines(BASE / "detections.jsonl"):
        f, c = row["frame"], row["camera"]
        if 7800 <= f < 9600 and (f % 5 == 0 or 8400 <= f < 8450):
            timestamps.setdefault(f, {})[c] = row["timestamp_us"]

    def render(pair):
        f, c = pair
        path = folder / f"{f}-{c}.jpg"
        src = root / f"images/sequence_1/cam_{c}/image_{f}.jpg"
        if not path.exists():
            try:
                with Image.open(src) as im:
                    im.draft("RGB", (640, 360))
                    im.resize((800, 450)).save(path, quality=84)
            except OSError:
                path.unlink(missing_ok=True)
                return False
        return True

    with ThreadPoolExecutor(max_workers=6) as pool:
        count = sum(
            pool.map(render, [(f, c) for f in timestamps for c in timestamps[f]])
        )
    if not count:
        raise ValueError("No validation frames available")
    (DEST / "clock.json").write_text(json.dumps(timestamps))
    groups = {
        t["key"]: j["identity"]
        for j in lines(Path("artifacts/phase6/journeys.jsonl"))
        for t in j["timeline"]
    }
    boxes = {}
    for track in lines(BASE / "tracklets.jsonl"):
        for obs in track["observations"]:
            f, c = obs["frame"], track["camera"]
            if 8400 <= f < 8450 and c in (1, 2):
                boxes.setdefault((f, c), []).append(
                    dict(track=track["key"], identity=groups[track["key"]], **obs)
                )
    fallback = DEST / "offline"
    fallback.mkdir(exist_ok=True)
    for (f, c), items in boxes.items():
        path = folder / f"{f}-{c}.jpg"
        if path.exists():
            overlay(path, items).save(fallback / path.name, quality=88)
    print(count, "validation previews")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    prepare(parser.parse_args().root)
