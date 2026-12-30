"""Read-only R7b audit of an R7a sequence folder."""

import argparse
import json
import math
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path

from scripts.data.convert_scout_video import CAMERAS, digest_file, read_manifest


def inspect_camera(root, name, meta):
    video = root / f"{name}.mp4"
    mapping = root / f"{name}.frames.jsonl"
    for path, key in [(video, "video"), (mapping, "frame_map")]:
        if digest_file(path) != meta[key + "_sha256"]:
            raise ValueError(f"Checksum mismatch for {path.name}")
    if meta["camera"] != name or meta["frame_map"] != mapping.name:
        raise ValueError("Camera or map identity mismatch")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height,duration,avg_frame_rate:frame=best_effort_timestamp_time",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    if result.stderr.strip():
        raise ValueError(result.stderr[:500])
    data = json.loads(result.stdout)
    stream = data["streams"][0]
    frames = data["frames"]
    rows = [
        json.loads(line) for line in mapping.read_text(encoding="utf-8").splitlines()
    ]
    if (
        len(rows) < 2
        or len(rows) != len(frames)
        or len(rows) != meta["frames"]
        or len(rows) != meta["source_frames"]
    ):
        raise ValueError("Frame counts disagree")
    if (stream["width"], stream["height"]) != (1920, 1080):
        raise ValueError("Unexpected resolution")
    fps = float(meta["playback_fps"])
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("Invalid playback rate")
    clocks = {}
    gaps = []
    duplicates = jumps = 0
    previous = None
    max_error = 0
    for i, (row, frame) in enumerate(zip(rows, frames, strict=True)):
        index = row["source_frame"]
        stamp = row["source_timestamp_seconds"]
        expected = (index - rows[0]["source_frame"]) / fps
        pts = float(frame["best_effort_timestamp_time"])
        if (
            type(index) is not int
            or index < 0
            or row["media_frame"] != i
            or not math.isfinite(stamp)
            or not math.isclose(row["media_time_seconds"], expected, abs_tol=1e-6)
        ):
            raise ValueError(f"Invalid mapping at frame {i}")
        max_error = max(max_error, abs(pts - expected))
        if previous is not None:
            if index <= previous or stamp < clocks[previous] or pts <= last_pts:
                raise ValueError(f"Timeline reversed or frame repeated at {i}")
            if index > previous + 1:
                gaps.append([previous + 1, index - 1])
            duplicates += stamp == clocks[previous]
            jumps += stamp - clocks[previous] > 0.25
        clocks[index] = stamp
        previous = index
        last_pts = pts
    duration = float(stream["duration"])
    if max_error > 0.5 / fps + 1e-6 or abs(duration - expected - 1 / fps) > 1 / fps:
        raise ValueError("Playback timing exceeds tolerance")
    if (rows[0]["source_timestamp_seconds"], stamp) != (
        meta["timestamp_start"],
        meta["timestamp_end"],
    ) or abs(duration - meta["duration_seconds"]) > 0.001:
        raise ValueError("Manifest interval mismatch")
    return dict(
        frames=len(rows),
        width=stream["width"],
        height=stream["height"],
        seconds=duration,
        average_fps=float(Fraction(stream["avg_frame_rate"])),
        video_bytes=video.stat().st_size,
        first=min(clocks),
        last=max(clocks),
        missing_ranges=gaps,
        duplicate_steps=duplicates,
        clock_jumps=jumps,
        max_pts_error_seconds=max_error,
    ), clocks


def audit(root, full, rate):
    manifest = read_manifest(root / "manifest.json")
    sequence = manifest["sequence"]
    roster = {f"cam_{i}" for i in CAMERAS[sequence]}
    present = set(manifest["cameras"])
    errors = {}
    cameras = {}
    timelines = {}
    for name in sorted(present & roster):
        try:
            meta = manifest["cameras"][name]
            if meta["sequence"] != sequence:
                raise ValueError("Sequence mismatch")
            info, clocks = inspect_camera(root, name, meta)
            cameras[name] = info
            timelines[name] = clocks
            if info["missing_ranges"] or (
                full
                and sequence == "sequence_2"
                and (info["first"], info["last"]) != (0, 11959)
            ):
                errors[name] = "Incomplete frame coverage"
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            ArithmeticError,
            subprocess.CalledProcessError,
        ) as exc:
            errors[name] = str(exc)
    common = (
        sorted(set.intersection(*(set(t) for t in timelines.values())))
        if timelines
        else []
    )
    skew = None
    if len(timelines) >= 2:
        if not common:
            errors["sync"] = "No common source frames"
        else:
            spreads = {}
            for index in common:
                stamps = [timeline[index] for timeline in timelines.values()]
                spreads[index] = max(stamps) - min(stamps)
            skew = max(spreads.values())
            if skew > 0.25:
                errors["sync"] = "Capture spread exceeds 250 ms. Review camera clocks."
    missing = sorted(roster - present)
    extra = sorted(
        (present | {p.stem for p in root.glob("*.mp4")}) - (present & roster)
    )
    hours = sum(c["seconds"] for c in cameras.values()) / 3600
    estimate = math.ceil(hours * rate * 1024**2)
    free = shutil.disk_usage(root).free
    passed = (
        bool(cameras)
        and not errors
        and not extra
        and free >= estimate
        and (not full or not missing)
    )
    return dict(
        sequence=sequence,
        scope="full" if full else "local",
        passed=passed,
        cameras=cameras,
        errors=errors,
        missing=missing,
        unexpected=extra,
        common_frames=len(common),
        max_capture_spread_seconds=skew,
        peak_source_frame=max(spreads, key=spreads.get) if skew is not None else None,
        frames_over_250ms=sum(value > 0.25 for value in spreads.values())
        if skew is not None else None,
        camera_hours=hours,
        estimated_index_bytes=estimate,
        free_bytes=free,
        mib_per_camera_hour=rate,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--mib-per-hour", type=float, default=64.3)
    args = parser.parse_args()
    if not math.isfinite(args.mib_per_hour) or args.mib_per_hour <= 0:
        parser.error("Supply a positive finite storage rate")
    report = audit(args.folder, args.full, args.mib_per_hour)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
