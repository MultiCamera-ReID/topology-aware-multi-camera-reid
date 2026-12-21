"""Offline SCOUT evaluation. This module is separate from the label-free worker."""

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

import numpy as np
from app.evaluation.tracking import detection_metrics, tracking_metrics


def ground_truth(path, start, end):
    frames = [[] for _ in range(end - start)]
    ignored = 0
    with path.open() as f:
        for line in f:
            fields = line.split(",")
            i = int(fields[0])
            if i < start or i >= end:
                continue
            pid = int(fields[1])
            x, y, w, h = map(float, fields[2:6])
            box = (max(x, 0), max(y, 0), min(x + w, 1920), min(y + h, 1080))
            if pid < 0 or box[2] <= box[0] or box[3] <= box[1]:
                ignored += 1
                continue
            frames[i - start].append((pid, box))
    return frames, ignored


def evaluate(root, out):
    manifest = json.loads((out / "manifest.json").read_bytes())
    args = manifest["args"]
    if (
        manifest["status"] != "complete"
        or args["dataset"] != "scout"
        or args["sequence"] != 1
    ):
        raise ValueError("Expected a completed SCOUT sequence 1 run")
    start, end = args["start_frame"], args["end_frame"]
    if not 7800 <= start < end <= 9600 or not set(args["cameras"]) <= set(range(8)):
        raise ValueError("Outside the validation protocol")
    detection = {cam: [None] * (end - start) for cam in args["cameras"]}
    tracks = {cam: [[] for _ in range(end - start)] for cam in args["cameras"]}
    with (out / "detections.jsonl").open() as f:
        for line in f:
            row = json.loads(line)
            cam = row["camera"]
            i = row["frame"] - start
            if not 0 <= i < end - start or detection[cam][i] is not None:
                raise ValueError("Duplicate or out-of-range frame")
            detection[cam][i] = row["detections"]
    with (out / "tracklets.jsonl").open() as f:
        for line in f:
            track = json.loads(line)
            for obs in track["observations"]:
                i = obs["frame"] - start
                if not 0 <= i < end - start:
                    raise ValueError("Out-of-range track")
                tracks[track["camera"]][i].append(
                    (track["key"], obs["detection"]["box"])
                )
    results = {}
    sources = {}
    for cam in args["cameras"]:
        if None in detection[cam]:
            raise ValueError("Missing frame record")
        path = root / f"annotations/mot_format/sequence_1/cam_{cam}.txt"
        sources[cam] = hashlib.sha256(path.read_bytes()).hexdigest()
        gt, ignored = ground_truth(path, start, end)
        row = dict(
            ignored_invalid=ignored,
            **detection_metrics(gt, detection[cam]),
            **tracking_metrics(gt, tracks[cam]),
        )
        results[cam] = row
        print(cam, row, flush=True)
    macro = {
        key: float(
            np.mean([row[key] for row in results.values() if row[key] is not None])
        )
        for key in (
            "precision",
            "recall",
            "ap50",
            "height64_recall",
            "idf1",
            "hota",
            "mota",
        )
        if any(row[key] is not None for row in results.values())
    }
    payload = dict(
        run=args["run_id"],
        label_hashes=sources,
        trackeval=importlib.metadata.version("trackeval"),
        score_threshold=0.25,
        minimum_saved_confidence=manifest["config"]["detector"]["confidence"],
        iou=0.5,
        per_camera=results,
        macro=macro,
    )
    print("Camera macro", macro)
    (out / "evaluation.json").write_text(json.dumps(payload, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=os.getenv("SCOUT_ROOT"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, default=Path("artifacts/runs"))
    options = parser.parse_args()
    if not options.root:
        parser.error("Provide --root or set SCOUT_ROOT")
    evaluate(options.root, options.output / options.run_id)
