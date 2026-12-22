"""Process raw camera streams. Run with python -m scripts.processing.run_pipeline."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import time
from pathlib import Path

import numpy as np
import psutil
import yaml
from app.detection.yolo import PersonDetector
from app.pipeline.ingestion import ScoutReader, VideoReader
from app.pipeline.runner import encode_run, process_camera
from app.reid.registry import build, resolve
from app.tracking.bytetrack import Tracker
from dotenv import load_dotenv


def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["scout", "video"], default="scout")
    parser.add_argument("--root", type=Path, default=os.getenv("SCOUT_ROOT") or None)
    parser.add_argument("--sequence", type=int, default=1)
    parser.add_argument("--cameras", type=int, nargs="+", required=True)
    parser.add_argument("--video-manifest", type=Path)
    parser.add_argument("--start-frame", type=int)
    parser.add_argument("--end-frame", type=int, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output", type=Path, default=Path("artifacts/runs"))
    parser.add_argument("--config", type=Path, default=Path("configs/pipeline.yaml"))
    parser.add_argument("--model-id")
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument(
        "--reference", type=Path, default=Path("artifacts/clip_reference")
    )
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.start_frame is None:
        args.start_frame = 7800 if args.dataset == "scout" else 0
    if args.threads < 1:
        parser.error("Expected a positive number of threads")
    if (
        not re.fullmatch("[A-Za-z0-9_-]+", args.run_id)
        or not 0 <= args.start_frame < args.end_frame
    ):
        parser.error("Invalid run ID or frame range")
    if min(args.cameras) < 0 or len(set(args.cameras)) != len(args.cameras):
        parser.error("Invalid camera list")
    if args.dataset == "scout":
        if (
            not args.root
            or args.sequence != 1
            or not 7800 <= args.start_frame < args.end_frame <= 9600
            or max(args.cameras) > 7
        ):
            parser.error("Use SCOUT root, sequence 1, cameras 0-7 and [7800,9600)")
        reader = ScoutReader(args.root, args.sequence)
    else:
        if not args.video_manifest:
            parser.error("--video-manifest required")
        videos = json.loads(args.video_manifest.read_text())
        reader = VideoReader(
            {int(k): v["path"] for k, v in videos.items()},
            {int(k): v.get("offset_us", 0) for k, v in videos.items()},
        )
    cfg = yaml.safe_load(args.config.read_text())
    if (
        min(
            cfg["detector"]["batch"],
            cfg["selection"]["batch"],
            cfg["selection"]["max_samples"],
        )
        < 1
    ):
        parser.error("Batch sizes and sample count must be positive")
    if cfg["detector"]["confidence"] > cfg["tracker"]["track_low_thresh"]:
        parser.error("Detector would discard ByteTrack recovery candidates")
    out = args.output / args.run_id
    if out.exists():
        parser.error("Run ID already exists. Select another ID.")
    out.mkdir(parents=True, exist_ok=False)
    (out / "crops").mkdir()
    started = time.perf_counter()
    model = resolve(args.model_id)
    manifest = dict(
        schema=1,
        status="running",
        args=vars(args),
        config=cfg,
        encoder=model,
        revision=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        dirty=bool(subprocess.check_output(["git", "status", "--porcelain"])),
        cameras={},
        environment={
            name: importlib.metadata.version(name)
            for name in (
                "ultralytics",
                "torch",
                "torchvision",
                "opencv-python",
                "numpy",
                "Pillow",
                "lapx",
            )
        },
        source_hashes={
            str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [Path(__file__), *sorted(Path("app").rglob("*.py"))]
        },
        inputs=(
            videos
            if args.dataset == "video"
            else {
                "sequence": args.sequence,
                "time_origin_s": reader.origin,
                "devices": {c: reader.device(c) for c in args.cameras},
                "timestamps_sha256": hashlib.sha256(
                    (
                        args.root
                        / f"timestamps/timestamps_sequence_{args.sequence}.json"
                    ).read_bytes()
                ).hexdigest(),
            }
        ),
    )

    def save():
        tmp = out / "manifest.tmp"
        tmp.write_text(json.dumps(manifest, indent=2, default=str))
        tmp.replace(out / "manifest.json")

    save()
    try:
        import cv2
        import torch

        torch.set_num_threads(args.threads)
        cv2.setNumThreads(1)
        os.environ["YOLO_AUTOINSTALL"] = "false"
        path = args.models / cfg["detector"]["weights"]
        manifest["detector_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        device = "cuda" if torch.cuda.is_available() else "cpu"
        manifest["device"] = device
        detector = PersonDetector(path, cfg["detector"], device)
        obs = []
        frames_processed = 0
        for cam in args.cameras:
            end = (
                videos[str(cam)].get("frames", args.end_frame)
                if args.dataset == "video"
                else args.end_frame
            )
            frames_processed += end - args.start_frame
            tracker = Tracker(cam, args.run_id, cfg["tracker"])
            selected, stats = process_camera(
                reader,
                cam,
                args.start_frame,
                end,
                tracker,
                detector,
                cfg,
                out,
            )
            obs.extend(selected)
            manifest["cameras"][cam] = stats
            print(cam, stats, flush=True)
            save()
        del detector, tracker
        encoder = build(model, args.reference, args.models) if obs else None
        keys, matrix = encode_run(obs, encoder, cfg, model["embedding_dimension"])
        np.savez(
            out / "descriptors.npz",
            keys=np.array(keys, dtype=str),
            vectors=matrix,
            model=json.dumps(model, sort_keys=True),
        )
        elapsed = time.perf_counter() - started
        memory = psutil.Process().memory_info()
        perf = dict(
            seconds=elapsed,
            frames_per_second=frames_processed / elapsed,
            peak_bytes=getattr(memory, "peak_wset", None),
            descriptors=len(keys),
        )
        if perf["peak_bytes"] is None:
            import resource

            perf["peak_bytes"] = (
                resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
            )
        (out / "performance.json").write_text(json.dumps(perf, indent=2))
        print(perf)
        manifest["status"] = "complete"
    except BaseException as exc:
        manifest.update(status="failed", reason=str(exc))
        raise
    finally:
        save()


if __name__ == "__main__":
    main()
