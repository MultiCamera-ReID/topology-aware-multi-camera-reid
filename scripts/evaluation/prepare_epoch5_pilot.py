"""Build frozen Phase 4 evaluation fixtures from verified tracking outputs.

Reuses read-only detection, tracking, crop, MOT annotation, and topology
artifacts without modifying source datasets or running redundant YOLO passes.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import yaml
from app.reid import registry
from PIL import Image


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def iou(a: list[float] | tuple[float, ...], b: tuple[float, ...]) -> float:
    left = max(a[0], b[0])
    top = max(a[1], b[1])
    right = min(a[2], b[2])
    bottom = min(a[3], b[3])
    inter = max(0.0, right - left) * max(0.0, bottom - top)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def load_pid_set(path: Path) -> set[int]:
    if not path.is_file():
        return set()
    with path.open(encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        col = "pid" if "pid" in (reader.fieldnames or []) else "identity"
        return {int(row[col]) for row in reader}


def load_development_splits(path: Path) -> tuple[set[int], set[int], set[str]]:
    train_pids, val_pids, crop_hashes = set(), set(), set()
    with path.open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            pid = int(row["pid"])
            if row["split"] == "train":
                train_pids.add(pid)
            elif row["split"] == "validation":
                val_pids.add(pid)
            if row.get("sha256"):
                crop_hashes.add(row["sha256"])
    return train_pids, val_pids, crop_hashes


def load_mot_window(
    mot_dir: Path, cameras: list[int], start_frame: int, end_frame: int
) -> dict[int, dict[int, list[tuple[int, tuple[float, float, float, float]]]]]:
    data: dict[int, dict[int, list[tuple[int, tuple[float, float, float, float]]]]] = {}
    for cam in cameras:
        cam_map: dict[int, list[tuple[int, tuple[float, float, float, float]]]] = (
            defaultdict(list)
        )
        with (mot_dir / f"cam_{cam}.txt").open(encoding="utf-8") as stream:
            for line in stream:
                parts = line.split(",")
                if len(parts) < 6:
                    continue
                frame = int(parts[0])
                if start_frame <= frame <= end_frame:
                    pid = int(parts[1])
                    x, y, w, h = map(float, parts[2:6])
                    cam_map[frame].append((pid, (x, y, x + w, y + h)))
        data[cam] = cam_map
    return data


def crop_luma_stats(path: Path) -> tuple[float, float]:
    with Image.open(path) as img:
        gray = np.asarray(img.convert("L"), dtype=np.float32)
    return float(gray.mean()), float(gray.std())


def occlusion_overlap(box: list[float], peers: list[list[float]]) -> float:
    area = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])
    if area <= 0:
        return 0.0
    max_ov = 0.0
    for other in peers:
        left = max(box[0], other[0])
        top = max(box[1], other[1])
        right = min(box[2], other[2])
        bottom = min(box[3], other[3])
        inter = max(0.0, right - left) * max(0.0, bottom - top)
        max_ov = max(max_ov, inter / area)
    return float(max_ov)


def build_scope_fixture(
    cfg: dict,
    scope_name: str,
    run_dir: Path,
    mot_all: dict,
    tracks_all: list[dict],
    obs_by_key: dict[str, list[dict]],
    boxes_by_cam_frame: dict[tuple[int, int], list[tuple[str, list[float]]]],
    splits: dict[str, set[int]],
    dev_crop_hashes: set[str],
    graph_data: dict,
    output_dir: Path,
    verify_crops: bool = True,
) -> dict:
    scope = cfg["scopes"][scope_name]
    cameras = sorted(scope["cameras"])
    cam_set = set(cameras)
    start_f = int(scope["start_frame"])
    end_f = int(scope["end_frame_inclusive"])
    gt_cfg = cfg["ground_truth"]
    iou_thr = float(gt_cfg["iou_threshold"])
    min_frames = int(gt_cfg["min_matched_frames"])
    min_purity = float(gt_cfg["min_purity"])
    excluded_review = set(gt_cfg.get("excluded_review_pids", []))

    eligible_tracks = []
    crop_records = []
    crop_hash_overlaps = 0
    seen_crops: set[str] = set()
    luma_values = []

    for track in tracks_all:
        cam = int(track["camera"])
        if cam not in cam_set:
            continue
        if track.get("exclusion") is not None:
            continue
        obs_list = obs_by_key.get(track["key"], [])
        if not obs_list:
            continue
        # Ensure all frames stay within declared interval.
        raw_obs = track["observations"]
        frames = [int(o["frame"]) for o in raw_obs]
        times_us = [int(o["timestamp_us"]) for o in raw_obs]
        if min(frames) > end_f or max(frames) < start_f:
            continue

        # MOT ground-truth assignment (majority IoU >= threshold).
        votes: Counter[int] = Counter()
        matched = 0
        confs = []
        max_occs = []
        for o in raw_obs:
            fr = int(o["frame"])
            det = o["detection"]
            box = det["box"]
            confs.append(float(det["confidence"]))
            peers = [
                pb
                for pk, pb in boxes_by_cam_frame.get((cam, fr), [])
                if pk != track["key"]
            ]
            max_occs.append(occlusion_overlap(box, peers))
            cands = mot_all.get(cam, {}).get(fr, [])
            if not cands:
                continue
            pid, best = max(
                ((p, iou(box, b)) for p, b in cands), key=lambda item: item[1]
            )
            if best >= iou_thr:
                votes[pid] += 1
                matched += 1

        gt_pid = None
        purity = None
        if votes:
            pid, count = votes.most_common(1)[0]
            ratio = count / matched
            if count >= min_frames and ratio >= min_purity:
                gt_pid = pid
                purity = float(ratio)

        # Crop records and digests.
        track_crops = []
        heights = []
        widths = []
        for obs in sorted(obs_list, key=lambda r: (int(r["frame"]), r["path"])):
            crop_path = run_dir / obs["path"]
            if not crop_path.is_file():
                raise FileNotFoundError(f"Missing crop: {crop_path}")
            bx = obs["box"]
            widths.append(float(bx[2] - bx[0]))
            heights.append(float(bx[3] - bx[1]))
            digest = sha256_file(crop_path) if verify_crops else ""
            if digest and digest in dev_crop_hashes:
                crop_hash_overlaps += 1
            seen_crops.add(digest or obs["path"])
            luma_mean, luma_std = crop_luma_stats(crop_path)
            luma_values.append(luma_mean)
            rec = {
                "track_key": track["key"],
                "camera": cam,
                "frame": int(obs["frame"]),
                "timestamp_us": int(obs["timestamp_us"]),
                "box": [float(v) for v in bx],
                "quality": float(obs["quality"]),
                "rel_path": obs["path"],
                "abs_path": str(crop_path),
                "sha256": digest,
                "luma_mean": round(luma_mean, 3),
                "luma_std": round(luma_std, 3),
            }
            crop_records.append(rec)
            track_crops.append(obs["path"])

        if gt_pid is None:
            split_tag = "unlabeled"
        elif gt_pid in splits["train"]:
            split_tag = "train_overlap"
        elif gt_pid in splits["validation"]:
            split_tag = "validation"
        elif gt_pid in splits["heldout"]:
            split_tag = "heldout_overlap"
        elif gt_pid in splits["faculty"]:
            split_tag = "faculty_overlap"
        elif gt_pid in splits["expanded_optional"]:
            split_tag = "expanded_optional_only"
        else:
            split_tag = "unseen_non_split"

        mean_h = float(np.mean(heights))
        mean_conf = float(np.mean(confs)) if confs else 0.0
        peak_occ = float(max(max_occs)) if max_occs else 0.0
        tags = []
        if mean_h < 96.0:
            tags.append("small_crop")
        if mean_conf < 0.45:
            tags.append("low_confidence")
        if peak_occ >= 0.25:
            tags.append("occluded_or_crowded")
        if gt_pid is not None and gt_pid in excluded_review:
            tags.append("flagged_review_pid")

        eligible_tracks.append(
            {
                "key": track["key"],
                "camera": cam,
                "local_id": track["local_id"],
                "start_frame": min(frames),
                "end_frame": max(frames),
                "start_us": min(times_us),
                "end_us": max(times_us),
                "num_obs": len(raw_obs),
                "num_crops": len(track_crops),
                "crop_paths": track_crops,
                "gt_pid": gt_pid,
                "gt_matched_frames": matched,
                "gt_purity": purity,
                "split_tag": split_tag,
                "mean_box_width": round(float(np.mean(widths)), 2),
                "mean_box_height": round(mean_h, 2),
                "mean_confidence": round(mean_conf, 4),
                "peak_occlusion_overlap": round(peak_occ, 4),
                "mean_luma": round(
                    float(
                        np.mean(
                            [c["luma_mean"] for c in crop_records[-len(track_crops) :]]
                        )
                    ),
                    2,
                ),
                "difficulty_tags": tags,
            }
        )

    # Tag cross-camera presence & absent-from-other-camera identities.
    cams_by_pid: dict[int, set[int]] = defaultdict(set)
    for t in eligible_tracks:
        if t["gt_pid"] is not None:
            cams_by_pid[t["gt_pid"]].add(t["camera"])

    for t in eligible_tracks:
        pid = t["gt_pid"]
        if pid is not None and len(cams_by_pid[pid]) == 1:
            t["difficulty_tags"].append("absent_from_other_cameras")

    # Lighting extremity tag based on scope-wide quartiles (deterministic).
    if luma_values:
        q10, q90 = np.percentile(luma_values, [10, 90])
        for t in eligible_tracks:
            if t["mean_luma"] <= q10 or t["mean_luma"] >= q90:
                t["difficulty_tags"].append("extreme_lighting")

    # Deterministic crop digest across the whole scope fixture.
    crop_manifest_sha = hashlib.sha256(
        "\n".join(
            sorted(f"{c['rel_path']}:{c['sha256']}" for c in crop_records)
        ).encode()
    ).hexdigest()

    # Summarize topology edges limited to this scope.
    scoped_edges = [
        e
        for e in graph_data.get("edges", [])
        if e["source"] in cam_set and e["target"] in cam_set
    ]

    labeled_tracks = [t for t in eligible_tracks if t["gt_pid"] is not None]
    labeled_pids = sorted({t["gt_pid"] for t in labeled_tracks})
    multi_cam_pids = sorted(p for p, cs in cams_by_pid.items() if len(cs) >= 2)
    absent_pids = sorted(p for p, cs in cams_by_pid.items() if len(cs) == 1)

    # Verify model fingerprints (read-only).
    base_cfg = registry.resolve()
    store_path = Path(cfg["sources"]["registry_store"])
    orig_store = registry.STORE
    try:
        registry.STORE = store_path
        cand_id = cfg["models"]["candidate"]["registry_id"]
        cand_cfg = registry.verified_model(cand_id)
    finally:
        registry.STORE = orig_store

    split_pid_counts = Counter()
    for p in labeled_pids:
        if p in splits["train"]:
            split_pid_counts["train_overlap"] += 1
        elif p in splits["validation"]:
            split_pid_counts["validation"] += 1
        elif p in splits["heldout"]:
            split_pid_counts["heldout_overlap"] += 1
        elif p in splits["faculty"]:
            split_pid_counts["faculty_overlap"] += 1
        elif p in splits["expanded_optional"]:
            split_pid_counts["expanded_optional_only"] += 1
        else:
            split_pid_counts["unseen_non_split"] += 1

    tag_counts = Counter(tag for t in eligible_tracks for tag in t["difficulty_tags"])
    config_sha = hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()

    fixture = {
        "schema": "epoch5-phase4-fixture-v1",
        "experiment_id": cfg["experiment_id"],
        "scope": scope,
        "config_sha256": config_sha,
        "source_run": str(run_dir),
        "source_manifest_sha256": sha256_file(run_dir / "manifest.json"),
        "source_tracklets_sha256": sha256_file(run_dir / "tracklets.jsonl"),
        "source_observations_sha256": sha256_file(run_dir / "observations.jsonl"),
        "source_descriptors_sha256": sha256_file(run_dir / "descriptors.npz"),
        "crops_manifest_sha256": crop_manifest_sha,
        "topology_graph_id": graph_data.get("graph", {}).get("id"),
        "topology_edges": scoped_edges,
        "models": {
            "control": {
                "registry_id": registry.fingerprint(base_cfg),
                "preprocessing": registry.appearance_preprocessing(False),
                "config": base_cfg,
            },
            "candidate": {
                "registry_id": registry.fingerprint(cand_cfg),
                "preprocessing": registry.appearance_preprocessing(True),
                "checkpoint_sha256": cand_cfg["training"]["checkpoint_sha256"],
                "archive_sha256": cand_cfg["training"]["archive_sha256"],
                "manifest_sha256": cand_cfg["training"]["manifest"],
                "config": cand_cfg,
            },
        },
        "summary": {
            "cameras": cameras,
            "eligible_tracks": len(eligible_tracks),
            "total_crops": len(crop_records),
            "labeled_tracks": len(labeled_tracks),
            "unlabeled_tracks": len(eligible_tracks) - len(labeled_tracks),
            "mean_purity": (
                round(float(np.mean([t["gt_purity"] for t in labeled_tracks])), 4)
                if labeled_tracks
                else None
            ),
            "unique_labeled_pids": len(labeled_pids),
            "cross_camera_pids": len(multi_cam_pids),
            "absent_single_camera_pids": len(absent_pids),
            "exact_crop_sha256_overlap_with_development": crop_hash_overlaps,
            "split_pid_counts": dict(split_pid_counts),
            "difficulty_tag_counts": dict(tag_counts),
        },
        "budgets": cfg["budgets"],
        "production_defaults": cfg["production_defaults"],
        "tracks": eligible_tracks,
        "crops": crop_records,
    }

    fixtures_dir = output_dir / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    out_path = fixtures_dir / f"{scope_name}.json"
    out_path.write_text(
        json.dumps(fixture, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote fixture {out_path}")
    print(json.dumps(fixture["summary"], indent=2))
    return fixture


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/experiments/clipreid_epoch5_pilot.yaml"),
    )
    parser.add_argument(
        "--scopes",
        nargs="+",
        default=["pilot_2cam", "expansion_8cam"],
        choices=["pilot_2cam", "expansion_8cam"],
    )
    parser.add_argument("--no-crop-hash", action="store_true")
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    sources = cfg["sources"]
    output_dir = Path(cfg["output_dir"])
    run_dir = Path(sources["verified_tracking_run"])
    mot_dir = Path(sources["mot_annotations"]).expanduser()
    part_dir = Path(sources["partitions_dir"])
    graph_data = json.loads(Path(sources["topology_graph"]).read_text(encoding="utf-8"))

    dev_train, dev_val, dev_hashes = load_development_splits(
        Path(sources["development_manifest"])
    )
    splits = {
        "train": dev_train | load_pid_set(part_dir / "sequence_1_train.csv"),
        "validation": dev_val | load_pid_set(part_dir / "sequence_1_validation.csv"),
        "heldout": load_pid_set(part_dir / "sequence_1_heldout.csv"),
        "faculty": load_pid_set(part_dir / "sequence_1_faculty.csv"),
        "expanded_optional": load_pid_set(
            part_dir / "sequence_1_expanded_optional.csv"
        ),
    }

    tracks_all = [
        json.loads(line)
        for line in (run_dir / "tracklets.jsonl").open(encoding="utf-8")
    ]
    obs_by_key: dict[str, list[dict]] = defaultdict(list)
    with (run_dir / "observations.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            rec = json.loads(line)
            obs_by_key[rec["key"]].append(rec)

    boxes_by_cam_frame: dict[tuple[int, int], list[tuple[str, list[float]]]] = (
        defaultdict(list)
    )
    for t in tracks_all:
        cam = int(t["camera"])
        for o in t["observations"]:
            boxes_by_cam_frame[(cam, int(o["frame"]))].append(
                (t["key"], o["detection"]["box"])
            )

    all_cams = sorted({c for s in args.scopes for c in cfg["scopes"][s]["cameras"]})
    min_f = min(cfg["scopes"][s]["start_frame"] for s in args.scopes)
    max_f = max(cfg["scopes"][s]["end_frame_inclusive"] for s in args.scopes)
    mot_all = load_mot_window(mot_dir, all_cams, min_f, max_f)

    for scope_name in args.scopes:
        build_scope_fixture(
            cfg,
            scope_name,
            run_dir,
            mot_all,
            tracks_all,
            obs_by_key,
            boxes_by_cam_frame,
            splits,
            dev_hashes,
            graph_data,
            output_dir,
            verify_crops=not args.no_crop_hash,
        )


if __name__ == "__main__":
    main()
