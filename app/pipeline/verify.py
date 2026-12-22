"""Validate a completed Phase 5 run before supplying it to association."""

import hashlib
import json
from collections import Counter, defaultdict

import numpy as np
from PIL import Image


def lines(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)


def verify(out):
    manifest = json.loads((out / "manifest.json").read_bytes())
    if manifest["status"] != "complete":
        raise ValueError("Run must be complete")
    args = manifest["args"]
    cameras = args["cameras"]
    start, end = args["start_frame"], args["end_frame"]
    ends = {
        c: (
            manifest.get("inputs", {}).get(str(c), {}).get("frames", end)
            if args["dataset"] == "video"
            else end
        )
        for c in cameras
    }
    steps = {c: start for c in cameras}
    timestamps = {}
    raw = Counter()
    for row in lines(out / "detections.jsonl"):
        c, i = row["camera"], row["frame"]
        if c not in steps or i != steps[c] or i >= ends[c]:
            raise ValueError("Frame stream out of order or out of scope")
        steps[c] += 1
        raw[c] += len(row["detections"])
        timestamps[c, i] = row["timestamp_us"]
    if any(index != ends[c] for c, index in steps.items()):
        raise ValueError("Incomplete detections")
    clock = {}
    for c in cameras:
        values = [timestamps[c, i] for i in range(start, ends[c])]
        diffs = [
            b - a
            for a, b in zip(values, values[1:], strict=False)
            if a is not None and b is not None
        ]
        clock[c] = dict(
            missing=values.count(None),
            repeated=diffs.count(0),
            reversed=sum(d < 0 for d in diffs),
            max_gap_us=max(diffs, default=None),
        )
    tracks = {}
    local = Counter()
    excluded = Counter()
    for row in lines(out / "tracklets.jsonl"):
        c, key = row["camera"], row["key"]
        if key in tracks or key != f"{args['run_id']}-c{c}-t{row['local_id']}":
            raise ValueError("Duplicate or incorrectly scoped tracklet")
        previous = start - 1
        frames = {}
        for obs in row["observations"]:
            i = obs["frame"]
            if i <= previous or timestamps[c, i] != obs["timestamp_us"]:
                raise ValueError("Track time or order mismatch")
            previous = i
            frames[i] = (obs["width"], obs["height"])
        if not frames:
            raise ValueError("Empty tracklet")
        local[c] += 1
        excluded[c] += int(row["exclusion"] is not None)
        tracks[key] = (c, frames, row["exclusion"])
    crops = Counter()
    by_key = defaultdict(set)
    for row in lines(out / "observations.jsonl"):
        key, i = row["key"], row["frame"]
        c, frames, reason = tracks[key]
        if (
            reason
            or c != row["camera"]
            or i in by_key[key]
            or row["timestamp_us"] != timestamps[c, i]
            or not 0 <= row["quality"] <= 1
        ):
            raise ValueError("Invalid observation")
        w, h = frames[i]
        x, y, r, b = row["box"]
        if not (0 <= x < r <= w and 0 <= y < b <= h):
            raise ValueError("Invalid crop extent")
        if row["path"] != f"crops/{key}-{i}.png":
            raise ValueError("Invalid crop reference")
        with Image.open(out / row["path"]) as image:
            if image.size != (r - x, b - y):
                raise ValueError("Crop size mismatch")
            image.verify()
        by_key[key].add(i)
        crops[c] += 1
    expected = {k for k, (_, _, reason) in tracks.items() if not reason}
    if set(by_key) != expected or any(
        len(v) > manifest["config"]["selection"]["max_samples"] for v in by_key.values()
    ):
        raise ValueError("Crop membership mismatch")
    for c in cameras:
        counts = manifest["cameras"][str(c)]
        for field, value in [
            ("detections", raw[c]),
            ("tracks", local[c]),
            ("crops", crops[c]),
            ("excluded", excluded[c]),
        ]:
            if value != counts[field]:
                raise ValueError(f"Count mismatch: {field}")
    with np.load(out / "descriptors.npz", allow_pickle=False) as archive:
        keys = archive["keys"].tolist()
        matrix = archive["vectors"]
        if len(keys) != len(expected) or set(keys) != expected:
            raise ValueError("Descriptor membership mismatch")
        if json.loads(archive["model"].item()) != manifest["encoder"]:
            raise ValueError("Wrong encoder")
        if matrix.shape != (
            len(keys),
            manifest["encoder"]["embedding_dimension"],
        ) or not np.allclose(np.linalg.norm(matrix, axis=1), 1, atol=1e-5):
            raise ValueError("Invalid descriptors")
    hashes = {}
    for name in (
        "manifest.json",
        "tracklets.jsonl",
        "observations.jsonl",
        "detections.jsonl",
        "descriptors.npz",
    ):
        with (out / name).open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return dict(
        frames=len(timestamps),
        detections=sum(raw.values()),
        tracks=len(tracks),
        crops=sum(crops.values()),
        excluded=sum(excluded.values()),
        descriptors=len(expected),
        clock=clock,
        hashes=hashes,
    )
