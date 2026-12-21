"""Evaluate matched Phase 5.1 runs with the separate TrackEval environment."""

import argparse
import json
from pathlib import Path

from app.pipeline.verify import lines, verify
from scripts.evaluation.evaluate_tracking import evaluate
from scripts.processing.benchmark_detector import CAMERAS, END, HASHES, START, VARIANTS


def protocol(name, manifest):
    model, size = VARIANTS[name]
    args = manifest["args"]
    expected = dict(
        dataset="scout",
        sequence=1,
        start_frame=START,
        end_frame=END,
        run_id=name,
        cameras=CAMERAS,
        threads=4,
    )
    config = manifest["config"]
    detector = config["detector"]
    if (
        manifest["status"] != "complete"
        or any(args[k] != v for k, v in expected.items())
        or manifest["detector_sha256"] != HASHES[model]
        or detector
        != dict(
            size=size, weights=f"yolov8{model}.pt", confidence=0.1, nms_iou=0.7, batch=4
        )
    ):
        raise ValueError(f"{name}: unexpected benchmark protocol")
    for cam in CAMERAS:
        stats = manifest["cameras"][str(cam)]
        if stats["frames"] != END - START or stats["missing"] or stats["errors"]:
            raise ValueError(f"{name}: incomplete camera {cam}")
    return [
        manifest[k]
        for k in ("inputs", "environment", "source_hashes", "device", "encoder")
    ] + [config["tracker"], config["selection"]]


def summarize(result, manifest, perf):
    cameras = result["per_camera"].values()

    def total(key):
        return sum(row[key] for row in cameras)

    small = total("reference_boxes") - total("height64_boxes")
    large_hits = sum(
        round(row["height64_boxes"] * (row["height64_recall"] or 0)) for row in cameras
    )
    matches = total("tracking_tp")
    elapsed = sum(row["seconds"] for row in manifest["cameras"].values())
    return dict(
        **result["macro"],
        pooled_small_recall=(total("tp") - large_hits) / small if small else None,
        small_boxes=small,
        switches=total("id_switches"),
        fragments=total("fragmentations"),
        switches_per_1k=1000 * total("id_switches") / matches if matches else None,
        fragments_per_1k=1000 * total("fragmentations") / matches if matches else None,
        camera_fps=len(CAMERAS) * (END - START) / elapsed,
        pipeline_fps=perf["frames_per_second"],
        peak_mib=perf["peak_bytes"] / 2**20,
        tracks=total("predicted_ids"),
        descriptors=perf["descriptors"],
    )


def coverage(tracks):
    total = represented = 0
    for track in tracks:
        count = len(track["observations"])
        total += count
        if track["exclusion"] is None:
            represented += count
    return dict(
        tracked_boxes=total,
        represented_boxes=represented,
        descriptor_coverage=represented / total if total else None,
    )


def rank(rows):
    return sorted(
        rows, key=lambda name: (rows[name]["idf1"], rows[name]["hota"]), reverse=True
    )


def compare(root, output):
    rows = {}
    reference = None
    report_path = output / "comparison.json"
    for name in VARIANTS:
        run = output / name
        manifest = json.loads((run / "manifest.json").read_bytes())
        signature = protocol(name, manifest)
        verified = verify(run)
        signature.append(verified["clock"])
        (run / "verification.json").write_text(json.dumps(verified, indent=2))
        perf = json.loads((run / "performance.json").read_bytes())
        if perf["descriptors"] != verified["descriptors"]:
            raise ValueError(f"{name}: inconsistent descriptor count")
        evaluate(root, run)
        result = json.loads((run / "evaluation.json").read_bytes())
        signature.append(result["label_hashes"])
        if reference is not None and reference != signature:
            raise ValueError(f"{name}: inputs, code or settings differ")
        reference = signature
        rows[name] = summarize(result, manifest, perf)
        rows[name].update(coverage(lines(run / "tracklets.jsonl")))
    report = json.dumps(
        dict(ranking=rank(rows), variants=rows), indent=2, allow_nan=False
    )
    report_path.write_text(report)
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/phase51"))
    args = parser.parse_args()
    compare(args.root, args.output)
