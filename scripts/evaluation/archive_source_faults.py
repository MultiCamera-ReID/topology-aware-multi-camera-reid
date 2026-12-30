"""Exercise 32 mapped archive folders and common source faults in isolation."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from app.storage.discovery import DiscoveryError, inspect_video, scan_folder
from scripts.processing.frame_video_fixture import convert_frames

CHANNELS = 32
FRAMES_PER_CLIP = 20
FPS = 10
FILENAME_FORMAT = "%Y%m%d_%H%M%S"


def _dataset_clips(dataset_root: Path, source_root: Path):
    camera_root = dataset_root / "images" / "sequence_1"
    folders = [camera_root / f"cam_{camera}" for camera in range(8)]
    if not all(folder.is_dir() for folder in folders):
        return None
    outputs = []
    for camera, folder in enumerate(folders):
        output = source_root / f"source_camera_{camera:02d}.mp4"
        convert_frames(
            folder, output, start_frame=0, frame_count=FRAMES_PER_CLIP, fps=FPS
        )
        outputs.append(output)
    return outputs


def _synthetic_clips(source_root: Path):
    import av
    from PIL import Image, ImageDraw

    outputs = []
    for camera in range(8):
        output = source_root / f"synthetic_camera_{camera:02d}.mp4"
        with av.open(str(output), mode="w", format="mp4") as container:
            stream = container.add_stream("mpeg4", rate=FPS)
            stream.width = 320
            stream.height = 180
            stream.pix_fmt = "yuv420p"
            for index in range(FRAMES_PER_CLIP):
                image = Image.new(
                    "RGB", (320, 180), (30 + camera * 20, 50 + index * 5, 90)
                )
                draw = ImageDraw.Draw(image)
                draw.rectangle((24 + index * 3, 30, 84 + index * 3, 165), fill="white")
                draw.text((8, 8), f"camera {camera} frame {index}", fill="black")
                frame = av.VideoFrame.from_image(image)
                for packet in stream.encode(frame):
                    container.mux(packet)
            for packet in stream.encode():
                container.mux(packet)
        outputs.append(output)
    return outputs


def _all_candidates(root: Path, mappings: dict[str, str], page_size: int):
    found = []
    cursor = None
    pages = 0
    while True:
        result = scan_folder(
            str(root),
            mappings,
            "UTC",
            FILENAME_FORMAT,
            limit=page_size,
            after_channel=cursor["channel"] if cursor else None,
            after_path=cursor["path"] if cursor else None,
        )
        found.extend(result["candidates"])
        pages += 1
        if not result["truncated"]:
            return found, pages
        cursor = result["next_cursor"]
        if cursor is None:
            raise RuntimeError("Discovery reported a truncated page without a cursor")


def _candidate(root: Path, channel: str, name: str):
    return root / "NVR" / f"Camera{channel:02d}" / name


def _scan(root, mappings, expected):
    rows, pages = _all_candidates(root, mappings, page_size=7)
    if len(rows) != expected:
        raise AssertionError(f"Expected {expected} candidates, found {len(rows)}")
    return rows, pages


def simulate(output_root: Path, dataset_root: Path | None):
    if output_root.exists() and any(output_root.iterdir()):
        raise FileExistsError(f"Simulation root must be empty: {output_root}")
    output_root.mkdir(parents=True, exist_ok=True)
    source_root = output_root / "source_clips"
    archive_root = output_root / "archive"
    source_root.mkdir()
    archive_root.mkdir()

    clips = _dataset_clips(dataset_root, source_root) if dataset_root else None
    source_kind = "SCOUT sequence_1 frames" if clips else "generated synthetic frames"
    if clips is None:
        clips = _synthetic_clips(source_root)

    mappings = {
        str(camera): f"NVR/Camera{camera:02d}" for camera in range(1, CHANNELS + 1)
    }
    channels_root = archive_root / "NVR"
    for camera in range(1, CHANNELS + 1):
        folder = channels_root / f"Camera{camera:02d}"
        folder.mkdir(parents=True)
        clip = clips[(camera - 1) % len(clips)]
        shutil.copy2(clip, folder / "20260102_101200.mp4")

    start = time.perf_counter()
    base, pages = _scan(archive_root, mappings, CHANNELS)
    initial_seconds = time.perf_counter() - start
    repeated, repeated_pages = _scan(archive_root, mappings, CHANNELS)
    if [item["relative_path"] for item in repeated] != [
        item["relative_path"] for item in base
    ]:
        raise AssertionError("Repeated discovery changed an unchanged inventory")

    growth = _candidate(archive_root, 1, "20260102_101500.mp4")
    shutil.copy2(clips[0], growth)
    grown, growth_pages = _scan(archive_root, mappings, CHANNELS + 1)

    duplicate = _candidate(archive_root, 1, "20260102_102000.mp4")
    shutil.copy2(growth, duplicate)
    first_hash = inspect_video(
        str(archive_root), growth.relative_to(archive_root).as_posix()
    )["fingerprint"]
    duplicate_hash = inspect_video(
        str(archive_root), duplicate.relative_to(archive_root).as_posix()
    )["fingerprint"]
    if first_hash != duplicate_hash:
        raise AssertionError(
            "Copied duplicate did not preserve its content fingerprint"
        )
    duplicated, duplicate_pages = _scan(archive_root, mappings, CHANNELS + 2)

    original = _candidate(archive_root, 1, "20260102_101200.mp4")
    previous = inspect_video(
        str(archive_root), original.relative_to(archive_root).as_posix()
    )
    replacement = original.with_suffix(".replacement.mp4")
    shutil.copy2(clips[1], replacement)
    os.replace(replacement, original)
    stat = original.stat()
    os.utime(
        original,
        ns=(stat.st_atime_ns, max(time.time_ns(), stat.st_mtime_ns + 1_000_000)),
    )
    updated = inspect_video(
        str(archive_root), original.relative_to(archive_root).as_posix()
    )
    if updated["fingerprint"] == previous["fingerprint"]:
        raise AssertionError("Replacement content did not create a new fingerprint")
    if (updated["bytes"], updated["modified_ns"]) == (
        previous["bytes"],
        previous["modified_ns"],
    ):
        raise AssertionError("Replacement did not change its scan signature")

    missing = _candidate(archive_root, 2, "20260102_101200.mp4")
    missing.unlink()
    missing_rows, missing_pages = _scan(archive_root, mappings, CHANNELS + 1)

    disconnected = channels_root / "Camera32"
    parked = channels_root / "Camera32.simulator-offline"
    disconnected.rename(parked)
    disconnect_rejected = False
    try:
        _all_candidates(archive_root, mappings, page_size=7)
    except DiscoveryError as error:
        disconnect_rejected = "missing or outside the root" in str(error)
    finally:
        parked.rename(disconnected)
    if not disconnect_rejected:
        raise AssertionError("A disconnected configured channel was not reported")
    reconnected, reconnect_pages = _scan(archive_root, mappings, CHANNELS + 1)

    broken = _candidate(archive_root, 3, "20260102_102500.mp4")
    broken.write_bytes(b"incomplete camera export")
    final_rows, final_pages = _scan(archive_root, mappings, CHANNELS + 2)
    decode_rejected = False
    try:
        inspect_video(str(archive_root), broken.relative_to(archive_root).as_posix())
    except DiscoveryError:
        decode_rejected = True
    if not decode_rejected:
        raise AssertionError("The corrupt clip unexpectedly passed video inspection")

    return {
        "source_kind": source_kind,
        "source_camera_clips": len(clips),
        "simulated_channels": CHANNELS,
        "events": {
            "initial_inventory": {
                "candidates": len(base),
                "pages": pages,
                "scan_seconds": round(initial_seconds, 4),
            },
            "unchanged_rescan": {"stable_inventory": True, "pages": repeated_pages},
            "folder_growth": {"candidates": len(grown), "pages": growth_pages},
            "duplicate_content": {
                "candidates": len(duplicated),
                "same_sha256": first_hash == duplicate_hash,
                "paths_remain_distinct": True,
                "pages": duplicate_pages,
            },
            "replacement": {
                "content_fingerprint_changed": True,
                "filesystem_signature_changed": True,
            },
            "missing_clip": {
                "candidates": len(missing_rows),
                "pages": missing_pages,
                "removed_path_absent": all(
                    row["relative_path"] != "NVR/Camera02/20260102_101200.mp4"
                    for row in missing_rows
                ),
            },
            "source_disconnect": {
                "reported_unavailable": disconnect_rejected,
                "reconnect_candidates": len(reconnected),
                "reconnect_pages": reconnect_pages,
            },
            "corrupt_clip": {
                "listed_by_metadata_scan": any(
                    row["relative_path"] == "NVR/Camera03/20260102_102500.mp4"
                    for row in final_rows
                ),
                "rejected_by_video_probe": decode_rejected,
                "final_pages": final_pages,
            },
        },
        "archive_root": str(archive_root),
        "scope_note": (
            "Filesystem discovery and fault handling only; 32-channel replay is "
            "not a throughput or Re-ID accuracy claim."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=Path(os.getenv("SCOUT_DATASET_ROOT", r"C:\Users\fayas\SCOUT_local")),
        help="SCOUT dataset root; uses its first 20 sequence_1 frames from 8 cameras",
    )
    parser.add_argument(
        "--synthetic-only",
        action="store_true",
        help="Do not read the dataset; generate eight small test clips instead",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        help="Keep the isolated generated archive here; the directory must be empty",
    )
    args = parser.parse_args()
    dataset_root = None if args.synthetic_only else args.dataset_root
    if dataset_root is not None and not dataset_root.is_dir():
        print(f"SCOUT dataset unavailable at {dataset_root}; using generated clips")
        dataset_root = None

    if args.output_root:
        result = simulate(args.output_root.expanduser().resolve(), dataset_root)
        print(json.dumps(result, indent=2))
    else:
        with tempfile.TemporaryDirectory(prefix="scout-m14-faults-") as temporary:
            result = simulate(Path(temporary), dataset_root)
            result["archive_root"] = "temporary sandbox (removed after report)"
            print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
