"""Convert a bounded SCOUT image-frame range into a temporary test video."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import av
from PIL import Image


def convert_frames(
    camera_dir: Path,
    output: Path,
    start_frame: int = 0,
    frame_count: int = 50,
    fps: int = 10,
) -> Path:
    """Encode contiguous ``image_N.jpg`` frames without modifying the source."""
    if start_frame < 0 or frame_count < 1 or fps < 1:
        raise ValueError(
            "Frame start must be nonnegative; count and FPS must be positive"
        )
    camera_dir = camera_dir.expanduser().resolve(strict=True)
    output = output.expanduser().resolve(strict=False)
    if output.suffix.lower() != ".mp4":
        raise ValueError("Output must use the .mp4 extension")
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.stem + ".partial" + output.suffix)
    if temporary.exists():
        raise FileExistsError(temporary)
    frames = [
        camera_dir / f"image_{index}.jpg"
        for index in range(start_frame, start_frame + frame_count)
    ]
    missing = [path.name for path in frames if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"Missing contiguous source frames: {', '.join(missing[:8])}"
        )

    try:
        with av.open(str(temporary), mode="w", format="mp4") as container:
            with Image.open(frames[0]) as image:
                width, height = image.size
            stream = container.add_stream("mpeg4", rate=fps)
            stream.width = width
            stream.height = height
            stream.pix_fmt = "yuv420p"
            for path in frames:
                with Image.open(path) as image:
                    rgb = image.convert("RGB")
                    frame = av.VideoFrame.from_image(rgb)
                for packet in stream.encode(frame):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)
        os.replace(temporary, output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--start-frame", type=int, default=0)
    parser.add_argument("--frame-count", type=int, default=50)
    parser.add_argument("--fps", type=int, default=10)
    args = parser.parse_args()
    output = convert_frames(
        args.camera_dir, args.output, args.start_frame, args.frame_count, args.fps
    )
    print(f"Created {output} from {args.frame_count} frames at {args.fps} FPS")


if __name__ == "__main__":
    main()
