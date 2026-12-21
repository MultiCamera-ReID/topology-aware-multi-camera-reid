"""Read-only SCOUT 1.0 inventory and potential training sample coverage."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from PIL import Image


def scan(root, out):
    out.mkdir(exist_ok=True, parents=True)
    report = {}
    for seq in ("sequence_1", "sequence_2"):
        timestamps = json.loads(
            (root / "timestamps" / f"timestamps_{seq}.json").read_bytes()
        )
        labels = root / "annotations/mot_format" / seq
        images = root / "images" / seq
        cams = {p.name for p in images.glob("cam_*")}
        report[seq] = info = dict(
            missing_labels=sorted(cams - {p.stem for p in labels.glob("*.txt")}),
            missing_media=sorted({p.stem for p in labels.glob("*.txt")} - cams),
            cameras={},
        )
        for cam in sorted(cams):
            folder = images / cam
            frames = {int(p.stem[6:]) for p in folder.glob("image_*.jpg")}
            device = json.loads((root / "calibrations" / f"{cam}.json").read_bytes())[
                "view_id"
            ].split("_")[0]
            if seq == "sequence_2":
                device = cam.replace("_", "")
            times = [timestamps.get(str(i), {}).get(device) for i in sorted(frames)]
            gaps = [
                round((b - a) * 1000)
                for a, b in zip(times, times[1:], strict=False)
                if a is not None and b is not None
            ]
            data = info["cameras"][cam] = dict(
                frames=len(frames),
                device=device,
                missing_times=times.count(None),
                missing_frames=len(set(map(int, timestamps)) - frames),
                irregular_intervals=sum(not 50 <= g <= 150 for g in gaps),
            )
            for index in (min(frames), max(frames) // 2, max(frames)):
                with Image.open(folder / f"image_{index}.jpg") as im:
                    im.load()
                    if im.size != (1920, 1080):
                        raise ValueError((seq, cam, index, im.size))
            path = labels / f"{cam}.txt"
            if path.exists():
                data["mot_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        print(seq, len(cams), flush=True)
    (out / "inventory.json").write_text(json.dumps(report, indent=2))


def coverage(root, out):
    out.mkdir(exist_ok=True, parents=True)
    counts = defaultdict(Counter)
    stats = Counter()
    spans = {}
    windows = ("train", "validation", "test", "faculty")
    with (out / "candidates.csv").open("w") as target:
        target.write("camera,frame,pid,x,y,w,h\n")
        for cam in range(8):
            path = root / f"annotations/mot_format/sequence_1/cam_{cam}.txt"
            with path.open() as f:
                for line in f:
                    frame, pid, x, y, w, h, flag, *_ = line.split(",")
                    frame, pid = int(frame), int(pid)
                    lo, hi = spans.get(pid, (frame, frame))
                    spans[pid] = min(lo, frame), max(hi, frame)
                    stats["rows"] += 1
                    if frame % 5:
                        continue
                    x, y, w, h = (int(float(v)) for v in (x, y, w, h))
                    if (
                        min(x, y) < 0
                        or x + w > 1920
                        or y + h > 1080
                        or w < 20
                        or h < 64
                    ):
                        continue
                    stats["candidates"] += 1
                    counts[pid][cam] += 1
                    target.write(f"{cam},{frame},{pid},{x},{y},{w},{h}\n")
    import bisect
    import csv

    cuts = [7800, 9600, 11400]
    with (
        (out / "candidates.csv").open() as source,
        (out / "pilot.csv").open("w", newline="") as dest,
    ):
        rows = csv.DictReader(source)
        writer = csv.DictWriter(dest, fieldnames=["split", *rows.fieldnames])
        writer.writeheader()
        used = set()
        for row in rows:
            pid = int(row["pid"])
            cam = int(row["camera"])
            lo, hi = spans[pid]
            partition = bisect.bisect_right(cuts, lo)
            if partition != bisect.bisect_right(cuts, hi):
                continue
            if counts[pid][cam] < 3 or sum(v >= 3 for v in counts[pid].values()) < 2:
                continue
            split = windows[partition]
            if pid not in used:
                used.add(pid)
                stats[split + "_ids"] += 1
            writer.writerow(dict(split=split, **row))
    pairs = Counter()
    for views in counts.values():
        cameras = sorted(c for c, n in views.items() if n >= 3)
        for a, b in combinations(cameras, 2):
            pairs[f"{a}-{b}"] += 1
        stats["multiview"] += int(len(cameras) >= 2)
    stats["ids_with_candidates"] = len(counts)
    print(stats, pairs)
    (out / "coverage.json").write_text(
        json.dumps(dict(stats=stats, pairs=pairs), indent=2)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--out", type=Path, default=Path("artifacts/scout"))
    args = parser.parse_args()
    coverage(args.root, args.out)
    scan(args.root, args.out)
