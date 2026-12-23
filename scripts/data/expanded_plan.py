"""Plan development-only Sequence 1 and independent Sequence 2 crop pools."""

import csv
import json
import math
from collections import Counter, defaultdict

from scripts.data.expanded_metadata import ARCH, DST, INV

# Do not let an identity observed in the original holdouts enter training.
CUT = 7800
DEMO_START = 10500
DEMO_END = 11700
DEMO_CAMS = [0, 2, 5, 6, 7, 8, 9, 10]


def plan(sequence):
    clocks = json.loads((DST / f"timestamps/timestamps_{sequence}.json").read_bytes())
    cameras = INV[sequence]["cameras"]
    groups = defaultdict(lambda: defaultdict(list))
    held = set()
    first = sequence == "sequence_1"
    for name, meta in cameras.items():
        cam = int(name[4:])
        label = DST / f"annotations/mot_format/{sequence}/{name}.txt"
        with label.open() as f:
            for line in f:
                frame, pid, *fields = line.split(",", 6)
                frame, pid = int(frame), int(pid)
                if pid < 0:
                    continue
                if frame >= (CUT if first else DEMO_START):
                    held.add(pid)
                    continue
                if frame % 5:
                    continue
                stamp = clocks.get(str(frame), {}).get(meta["device"])
                if stamp is None or not math.isfinite(stamp):
                    continue
                x, y, w, h = (int(float(v)) for v in fields[:4])
                if min(x, y) < 0 or w < 20 or h < 64 or x + w > 1920 or y + h > 1080:
                    continue
                groups[pid][cam].append((frame, x, y, w, h, stamp))
    eligible = {}
    for pid, views in groups.items():
        if pid in held:
            continue
        qualified = {cam: sorted(rows) for cam, rows in views.items() if len(rows) >= 3}
        if len(qualified) >= 2:
            eligible[pid] = qualified
    counts = Counter()
    role = "train_candidates" if first else "evaluation_only"
    with (ARCH / f"{role}.plan.csv").open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow("sequence,role,pid,camera,frame,x,y,w,h,timestamp".split(","))
        for pid, views in sorted(eligible.items()):
            for cam, rows in sorted(views.items()):
                n = min(12, len(rows))
                for i in range(n):
                    row = rows[(2 * i + 1) * len(rows) // (2 * n)]
                    out.writerow([sequence, role, pid, cam, *row])
                    counts[cam] += 1
    print(
        role,
        len(eligible),
        "IDs",
        sum(counts.values()),
        "crops",
        sorted(counts.items()),
        flush=True,
    )
    if not first:
        print(
            "Demo missing timestamps",
            sum(
                clocks.get(str(i), {}).get(f"cam{c}") is None
                for c in DEMO_CAMS
                for i in range(DEMO_START, DEMO_END)
            ),
        )


if __name__ == "__main__":
    plan("sequence_1")
    plan("sequence_2")
