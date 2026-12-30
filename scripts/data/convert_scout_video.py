"""Build resumable, timestamp-aware MP4 files from SCOUT image sequences."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

CAMERA = re.compile(r"cam_(\d+)$")
FRAME = re.compile(r"image_(\d+)\.jpg$", re.IGNORECASE)
SEQUENCES = {"sequence_1": 1, "sequence_2": 2}
CAMERAS = {
    "sequence_1": tuple(range(25)),
    "sequence_2": (0, 2, *range(5, 25)),
}
GAP_SECONDS = 0.25
FORMAT = "scout-timestamped-mp4-v1"
DEFAULT_FPS = 10.0
ENCODING_PROFILE = {
    "codec": "libx264",
    "input_timebase": "playback-fps",
    "preset": "medium",
    "crf": 18,
    "pixel_format": "yuv420p",
}


@dataclass(frozen=True)
class FrameEntry:
    frame: int
    timestamp: float
    sha256: str


def digest_file(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def ffmpeg_path(value: str | None) -> str:
    executable = value or shutil.which("ffmpeg")
    if not executable:
        raise RuntimeError("FFmpeg is required. Install it or pass --ffmpeg.")
    completed = subprocess.run(
        [executable, "-version"], capture_output=True, text=True, check=False
    )
    if completed.returncode:
        raise RuntimeError(f"Could not run FFmpeg at {executable}.")
    return executable


def ffprobe_path(ffmpeg: str) -> str:
    sibling = Path(ffmpeg).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    executable = str(sibling) if sibling.is_file() else shutil.which("ffprobe")
    if not executable:
        raise RuntimeError("FFprobe is required alongside FFmpeg.")
    return executable


def timestamp_map(dataset: Path, sequence: str, camera: str) -> dict[int, float]:
    sequence_number = SEQUENCES[sequence]
    path = dataset / "timestamps" / f"timestamps_{sequence}.json"
    with path.open(encoding="utf-8") as source:
        data = json.load(source)
    if sequence_number == 2:
        device = camera.replace("_", "")
    else:
        calibration = dataset / "calibrations" / f"{camera}.json"
        with calibration.open(encoding="utf-8") as source:
            view = json.load(source)["view_id"]
        device = view.split("_")[0]
    result = {}
    for frame, clocks in data.items():
        stamp = clocks.get(device)
        if isinstance(stamp, (int, float)) and stamp == stamp:
            result[int(frame)] = float(stamp)
    return result


def discover(
    dataset: Path, sequence: str, camera: str, images: Path | None = None
) -> list[FrameEntry]:
    folder = (images or dataset / "images" / sequence) / camera
    if not folder.is_dir():
        raise FileNotFoundError(f"Camera image folder does not exist: {folder}")
    times = timestamp_map(dataset, sequence, camera)
    entries = []
    for path in folder.glob("image_*.jpg"):
        match = FRAME.fullmatch(path.name)
        if match and int(match.group(1)) in times:
            entries.append(
                FrameEntry(
                    frame=int(match.group(1)),
                    timestamp=times[int(match.group(1))],
                    sha256=digest_file(path),
                )
            )
    entries.sort(key=lambda row: row.frame)
    if len(entries) < 2:
        raise ValueError(f"{camera} has fewer than two timestamped frames.")
    return entries


def source_signature(entries: list[FrameEntry]) -> str:
    body = json.dumps(
        [asdict(row) for row in entries], separators=(",", ":"), sort_keys=True
    )
    return hashlib.sha256(body.encode()).hexdigest()


def manifest_path(output: Path, sequence: str) -> Path:
    return output / sequence / "manifest.json"


def read_manifest(path: Path) -> dict:
    if not path.is_file():
        return {"format": FORMAT, "sequence": None, "cameras": {}}
    with path.open(encoding="utf-8") as source:
        report = json.load(source)
    if report.get("format") != FORMAT or not isinstance(report.get("cameras"), dict):
        raise ValueError(f"Unknown conversion manifest format: {path}")
    return report


def write_manifest(path: Path, report: dict) -> None:
    temporary = path.with_suffix(".json.partial")
    temporary.parent.mkdir(parents=True, exist_ok=True)
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def ffconcat_quote(path: Path) -> str:
    return str(path.resolve()).replace("'", "'\\''")


def write_concat(
    path: Path, folder: Path, entries: list[FrameEntry], fps: float
) -> None:
    lines = ["ffconcat version 1.0"]
    for index, entry in enumerate(entries):
        frame = folder / f"image_{entry.frame}.jpg"
        lines.append(f"file '{ffconcat_quote(frame)}'")
        # JPEG demuxers default to 25 fps, rounding 100 ms to 120 ms.
        lines.append(f"option framerate {fps:.12g}")
        if index + 1 < len(entries):
            duration = (entries[index + 1].frame - entry.frame) / fps
        else:
            duration = 1 / fps
        lines.append(f"duration {duration:.9f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_frame_map(path: Path, entries: list[FrameEntry], fps: float) -> None:
    first_frame = entries[0].frame
    with path.open("w", encoding="utf-8", newline="\n") as target:
        for media_index, entry in enumerate(entries):
            row = {
                "media_frame": media_index,
                "media_time_seconds": (entry.frame - first_frame) / fps,
                "source_frame": entry.frame,
                "source_timestamp_seconds": entry.timestamp,
            }
            target.write(json.dumps(row, separators=(",", ":")) + "\n")


def verify_video(executable: str, probe: str, video: Path, expected: int) -> dict:
    result = subprocess.run(
        [
            executable,
            "-v",
            "error",
            "-i",
            str(video),
            "-map",
            "0:v:0",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode or result.stderr.strip():
        detail = result.stderr[-1000:]
        raise ValueError(f"FFmpeg could not decode {video.name}: {detail}")
    probed = subprocess.run(
        [
            probe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-count_frames",
            "-show_entries",
            "stream=width,height,nb_read_frames,duration,avg_frame_rate",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    stream = json.loads(probed.stdout)["streams"][0]
    if int(stream["nb_read_frames"]) != expected:
        actual = stream["nb_read_frames"]
        raise ValueError(f"{video.name} contains {actual} frames, expected {expected}.")
    if (stream["width"], stream["height"]) != (1920, 1080):
        raise ValueError(f"{video.name} has unexpected resolution.")
    return {
        "frames": expected,
        "width": stream["width"],
        "height": stream["height"],
        "duration_seconds": float(stream["duration"]),
        "average_frame_rate": stream["avg_frame_rate"],
        "video_bytes": video.stat().st_size,
        "video_sha256": digest_file(video),
    }


def convert_camera(
    dataset: Path,
    output: Path,
    sequence: str,
    camera: str,
    executable: str,
    probe: str,
    fps: float,
    images: Path | None = None,
) -> dict:
    entries = discover(dataset, sequence, camera, images)
    signature = source_signature(entries)
    video = output / sequence / f"{camera}.mp4"
    state_path = output / sequence / f".{camera}.state.json"
    state = {
        "format": FORMAT,
        "sequence": sequence,
        "camera": camera,
        "source_signature": signature,
        "source_frames": len(entries),
        "timestamp_start": entries[0].timestamp,
        "timestamp_end": entries[-1].timestamp,
        "playback_fps": fps,
        "playback_timing": "source-frame-index",
        "encoding_profile": ENCODING_PROFILE,
        "timestamp_duplicate_steps": sum(
            b.timestamp == a.timestamp
            for a, b in zip(entries, entries[1:], strict=False)
        ),
        "timestamp_decreasing_steps": sum(
            b.timestamp < a.timestamp
            for a, b in zip(entries, entries[1:], strict=False)
        ),
    }
    frame_map = output / sequence / f"{camera}.frames.jsonl"
    if video.is_file() and state_path.is_file() and frame_map.is_file():
        prior = json.loads(state_path.read_text(encoding="utf-8"))
        if (
            prior.get("source_signature") == signature
            and prior.get("playback_fps") == fps
            and prior.get("encoding_profile") == ENCODING_PROFILE
            and prior.get("frame_map_sha256") == digest_file(frame_map)
        ):
            checked = verify_video(executable, probe, video, len(entries))
            if prior.get("video_sha256") == checked["video_sha256"]:
                return {
                    **state,
                    **checked,
                    "frame_map": frame_map.name,
                    "frame_map_sha256": prior["frame_map_sha256"],
                    "status": "verified-existing",
                }

    video.parent.mkdir(parents=True, exist_ok=True)
    partial = video.with_name(f".{camera}.partial.mp4")
    partial.unlink(missing_ok=True)
    concat = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            suffix=".ffconcat",
            prefix=f"{camera}-",
            dir=video.parent,
            delete=False,
        ) as handle:
            concat = Path(handle.name)
        write_concat(
            concat, (images or dataset / "images" / sequence) / camera, entries, fps
        )
        completed = subprocess.run(
            [
                executable,
                "-hide_banner",
                "-loglevel",
                "error",
                "-xerror",
                "-y",
                "-safe",
                "0",
                "-f",
                "concat",
                "-i",
                str(concat),
                "-fps_mode",
                "vfr",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-video_track_timescale",
                "90000",
                str(partial),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode:
            raise RuntimeError(completed.stderr[-2000:])
        checked = verify_video(executable, probe, partial, len(entries))
        os.replace(partial, video)
        write_frame_map(frame_map, entries, fps)
        result = {
            **state,
            **checked,
            "frame_map": frame_map.name,
            "frame_map_sha256": digest_file(frame_map),
            "status": "converted",
        }
        state_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result
    finally:
        partial.unlink(missing_ok=True)
        if concat is not None:
            concat.unlink(missing_ok=True)


def convert(
    dataset: Path,
    output: Path,
    sequence: str,
    cameras: list[str],
    executable: str,
    probe: str,
    fps: float,
    images: Path | None = None,
) -> dict:
    dataset = dataset.expanduser().resolve(strict=True)
    output = output.expanduser().resolve()
    images = (images or dataset / "images" / sequence).resolve(strict=True)
    if output.is_relative_to(dataset / "images") or output.is_relative_to(images):
        raise ValueError("Keep converted videos outside the source image tree")
    results = []
    old = read_manifest(manifest_path(output, sequence))
    report = {
        "format": FORMAT,
        "sequence": sequence,
        "dataset": str(dataset),
        "cameras": dict(old["cameras"]),
    }
    for camera in cameras:
        if not CAMERA.fullmatch(camera):
            raise ValueError(f"Invalid camera folder name: {camera}")
        result = convert_camera(
            dataset, output, sequence, camera, executable, probe, fps, images
        )
        report["cameras"][camera] = result
        write_manifest(manifest_path(output, sequence), report)
        results.append(result)
        print(
            f"{camera}: {result['status']}, {result['frames']} frames, "
            f"{result['duration_seconds']:.3f} s, {result['video_bytes']} bytes",
            flush=True,
        )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sequence", choices=tuple(SEQUENCES), required=True)
    parser.add_argument("--camera", action="append", dest="cameras")
    parser.add_argument("--ffmpeg")
    parser.add_argument(
        "--images", type=Path, help="Sequence folder containing cam_N directories"
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=DEFAULT_FPS,
        help="Playback rate inferred from SCOUT frame numbering (default: 10).",
    )
    args = parser.parse_args()
    executable = ffmpeg_path(args.ffmpeg)
    probe = ffprobe_path(executable)
    images = args.images or args.dataset / "images" / args.sequence
    cameras = args.cameras or [
        f"cam_{camera}"
        for camera in CAMERAS[args.sequence]
        if (images / f"cam_{camera}").is_dir()
    ]
    if not cameras:
        raise SystemExit("No camera folders found for this sequence.")
    if not math.isfinite(args.fps) or args.fps <= 0:
        parser.error("--fps must be greater than zero")
    convert(
        args.dataset,
        args.output,
        args.sequence,
        cameras,
        executable,
        probe,
        args.fps,
        images,
    )


if __name__ == "__main__":
    main()
