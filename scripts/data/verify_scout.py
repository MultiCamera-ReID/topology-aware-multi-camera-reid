"""Verify SCOUT split and box provenance against independent raw projections."""

import argparse
import csv
import hashlib
import json
from bisect import bisect_right
from collections import Counter
from pathlib import Path

import ijson


def check(root, data):
    splits = ("train", "validation", "test", "faculty")
    ids = {}
    boxes = {}
    with (data / "pilot.csv").open() as src:
        for row in csv.DictReader(src):
            pid, cam, f, x, y, w, h = (
                int(row[k]) for k in "pid camera frame x y w h".split()
            )
            split = row["split"]
            if (
                ids.setdefault(pid, split) != split
                or split != splits[bisect_right([7800, 9600, 11400], f)]
            ):
                raise ValueError("Partition mismatch")
            key = (f, pid, f"cam_{cam}")
            if key in boxes:
                raise ValueError("Duplicate annotation")
            boxes[key] = [[x, y], [x + w, y + h]]
    with (data / "development.csv").open() as src:
        for r in csv.DictReader(src):
            key = (int(r["frame"]), int(r["pid"]), "cam_" + r["camera"])
            if (
                key not in boxes
                or ids[key[1]] != r["split"]
                or r["split"] not in splits[:2]
            ):
                raise ValueError("Invalid development record")
    total = len(boxes)
    mismatch = 0
    conflicts = set()
    cams = {f"cam_{i}" for i in range(8)}
    seq = root / "annotations/raw/annotations_sequence_1_raw.json"
    with seq.open("rb") as src:
        for frame in ijson.items(src, "frames.item", use_float=True):
            f = frame["frame_id"]
            for obj in frame["annotations"]:
                pid = obj["track_id"]
                if pid not in ids:
                    continue
                for cam, box in obj["projections_2d"].items():
                    if cam not in cams:
                        continue
                    if ids[pid] != splits[bisect_right([7800, 9600, 11400], f)]:
                        conflicts.add(pid)
                    expected = boxes.pop((f, pid, cam), None)
                    if expected is not None and box != expected:
                        mismatch += 1
    report = dict(
        ids=Counter(ids.values()),
        boxes=total,
        missing=len(boxes),
        mismatches=mismatch,
        conflicts=len(conflicts),
    )
    for name in ("pilot.csv", "development.csv", "inventory.json"):
        report[name] = hashlib.sha256((data / name).read_bytes()).hexdigest()
    print(report)
    if mismatch or boxes or conflicts:
        raise ValueError("Review annotations before freezing")
    (data / "split_verified.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--data", type=Path, default=Path("artifacts/scout"))
    args = parser.parse_args()
    check(args.root, args.data)
