"""Run the Phase 5.1 validation sweep in independent worker processes."""

import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path

VARIANTS = {
    "a_n640": ("n", 640),
    "b_n960": ("n", 960),
    "c_n1280": ("n", 1280),
    "d_s960": ("s", 960),
    "e_s1280": ("s", 1280),
}
HASHES = {
    "n": "d288c000c6f2502c6fb6879c84d1f7f97d65819a99cc4d8e2801abe8af4c1e0f",
    "s": "1f47a78bf100391c2a140b7ac73a1caae18c32779be7d310658112f7ac9aa78a",
}
START, END = 8400, 8448
CAMERAS = list(range(8))


def main():
    import yaml

    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/phase51"))
    parser.add_argument(
        "--variants", choices=VARIANTS, nargs="+", default=list(VARIANTS)
    )
    args = parser.parse_args()
    if len(set(args.variants)) != len(args.variants):
        parser.error("Choose each variant only once.")
    cfg = yaml.safe_load(Path("configs/pipeline.yaml").read_text())
    if cfg["detector"] != dict(
        weights="yolov8n.pt", size=640, confidence=0.1, nms_iou=0.7, batch=4
    ):
        parser.error("Expected the original Phase 5 detector configuration.")
    for name in args.variants:
        model, _ = VARIANTS[name]
        weights = f"yolov8{model}.pt"
        if (
            hashlib.sha256((Path("models") / weights).read_bytes()).hexdigest()
            != HASHES[model]
        ):
            parser.error(f"Unexpected weights for {weights}")
        if (args.output / name).exists() or (args.output / f"{name}.yaml").exists():
            parser.error(
                f"{name} already exists. Choose a fresh output or remaining variants."
            )
    args.output.mkdir(parents=True, exist_ok=True)
    for name in args.variants:
        model, size = VARIANTS[name]
        cfg["detector"].update(weights=f"yolov8{model}.pt", size=size)
        config = args.output / f"{name}.yaml"
        config.write_text(yaml.safe_dump(cfg))
        subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.processing.run_pipeline",
                "--root",
                str(args.root),
                "--output",
                str(args.output),
                "--config",
                str(config),
                "--run-id",
                name,
                "--start-frame",
                str(START),
                "--end-frame",
                str(END),
                "--cameras",
                *map(str, CAMERAS),
            ],
            check=True,
            env=dict(
                os.environ,
                OMP_NUM_THREADS="4",
                OPENBLAS_NUM_THREADS="1",
                YOLO_AUTOINSTALL="false",
            ),
        )


if __name__ == "__main__":
    main()
