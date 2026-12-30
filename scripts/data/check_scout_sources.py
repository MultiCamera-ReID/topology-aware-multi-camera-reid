"""Read-only check of the Sequence 2 source roster before full conversion."""

import argparse
import json
import math
from pathlib import Path

from scripts.data.convert_scout_video import CAMERAS, FRAME, timestamp_map

EXPECTED = set(range(11960))


def ranges(values):
    spans = []
    for value in sorted(values):
        if spans and spans[-1][1] + 1 == value:
            spans[-1][1] = value
        else:
            spans.append([value, value])
    return spans


def inventory(dataset, images):
    cameras = {}
    roster = [f"cam_{number}" for number in CAMERAS["sequence_2"]]
    for name in roster:
        folder = images / name
        times = timestamp_map(dataset, "sequence_2", name)
        timed = {i for i, t in times.items() if math.isfinite(t)}
        found = set()
        size = 0
        invalid = []
        if folder.is_dir():
            for path in folder.iterdir():
                match = FRAME.fullmatch(path.name)
                if not match:
                    continue
                number = int(match[1])
                length = path.stat().st_size
                if (
                    path.name != f"image_{number}.jpg"
                    or not length
                    or not path.is_file()
                ):
                    invalid.append(path.name)
                    continue
                found.add(number)
                size += length
        clocks = [times[i] for i in sorted(timed & EXPECTED)]
        reversed_steps = sum(b < a for a, b in zip(clocks, clocks[1:], strict=False))
        cameras[name] = dict(
            present=folder.is_dir(),
            bytes=size,
            usable=len(found & timed & EXPECTED),
            missing_images=ranges(EXPECTED - found),
            missing_times=ranges(EXPECTED - timed),
            untimed_images=ranges(found - timed),
            outside_window=ranges(found - EXPECTED),
            invalid=sorted(invalid),
            reversed_steps=reversed_steps,
            ready=EXPECTED <= (found & timed)
            and not invalid
            and not reversed_steps
            and not ((found & timed) - EXPECTED),
        )
    return dict(
        ready=all(c["ready"] for c in cameras.values()),
        present=sum(c["present"] for c in cameras.values()),
        expected=len(roster),
        usable=sum(c["usable"] for c in cameras.values()),
        required_frames=len(roster) * len(EXPECTED),
        total_bytes=sum(c["bytes"] for c in cameras.values()),
        unexpected=sorted(p.name for p in images.glob("cam_*") if p.name not in roster),
        cameras=cameras,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--images", type=Path)
    args = parser.parse_args()
    images = args.images or args.dataset / "images" / "sequence_2"
    report = inventory(args.dataset, images)
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
