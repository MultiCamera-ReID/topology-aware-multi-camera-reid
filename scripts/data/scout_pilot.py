"""Build a bounded SCOUT development set. Never export test or faculty crops."""

import argparse
import csv
import hashlib
from collections import defaultdict
from pathlib import Path

from PIL import Image


def prepare(root, output):
    groups = defaultdict(list)
    partitions = {}
    with (output / "pilot.csv").open() as stream:
        for row in csv.DictReader(stream):
            pid = int(row["pid"])
            split = row["split"]
            if partitions.setdefault(pid, split) != split:
                raise ValueError("Identity leakage")
            if split in ("train", "validation"):
                groups[split, pid, int(row["camera"])].append(row)
    by_frame = defaultdict(list)
    for (_split, _pid, cam), rows in groups.items():
        for i in (len(rows) // 4, len(rows) // 2, 3 * len(rows) // 4):
            row = rows[i]
            by_frame[cam, int(row["frame"])].append(row)
    crops = output / "pilot_crops"
    crops.mkdir(exist_ok=True)
    hashes = set()
    with (output / "development.tmp").open("w", newline="") as dest:
        writer = csv.writer(dest)
        writer.writerow("split,pid,camera,frame,path,sha256".split(","))
        for (cam, frame), rows in sorted(by_frame.items()):
            source = root / f"images/sequence_1/cam_{cam}/image_{frame}.jpg"
            with Image.open(source) as im:
                for row in rows:
                    x, y, w, h = (int(row[k]) for k in ("x", "y", "w", "h"))
                    crop = im.crop((x, y, x + w, y + h))
                    path = crops / f"{cam}_{frame}_{row['pid']}.png"
                    crop.save(path)
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    if digest in hashes:
                        raise ValueError(f"Duplicate crop {path}")
                    hashes.add(digest)
                    writer.writerow(
                        [
                            row["split"],
                            row["pid"],
                            cam,
                            frame,
                            path.relative_to(output).as_posix(),
                            digest,
                        ]
                    )
    (output / "development.tmp").replace(output / "development.csv")
    print(len(hashes), "unique crops")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, default=Path("artifacts/scout"))
    args = parser.parse_args()
    prepare(args.root, args.out)
