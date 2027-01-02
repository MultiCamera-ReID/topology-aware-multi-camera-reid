"""Safe, read-only discovery of video files in an operator configured root."""

from __future__ import annotations

import base64
import hashlib
import io
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

VIDEO_EXTENSIONS = {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".ts"}


class DiscoveryError(ValueError):
    """A discovery root or candidate does not satisfy its safety contract."""


def configured_root(value: str, allowed_root: str | None = None) -> Path:
    root = Path(value).expanduser()
    if not root.is_absolute():
        raise DiscoveryError("Configure an absolute local or mounted archive root")
    try:
        root = root.resolve(strict=True)
    except OSError as error:
        raise DiscoveryError("Configured archive root is unavailable") from error
    if not root.is_dir():
        raise DiscoveryError("Configured archive root is not a directory")
    if allowed_root:
        try:
            allowed = Path(allowed_root).expanduser().resolve(strict=True)
            root.relative_to(allowed)
        except (OSError, ValueError) as error:
            raise DiscoveryError(
                "Configured root must remain inside the mounted archive root"
            ) from error
    return root


def channel_directories(root: Path, channel_paths: dict[str, str]) -> dict[str, Path]:
    if not channel_paths:
        raise DiscoveryError("Configure channel_paths before scanning")
    resolved: dict[str, Path] = {}
    seen: set[Path] = set()
    for channel, relative in channel_paths.items():
        if not isinstance(channel, str) or not channel.strip():
            raise DiscoveryError("Channel names must be nonempty strings")
        if not isinstance(relative, str) or not relative.strip():
            raise DiscoveryError("Each channel needs a relative folder path")
        path = Path(relative)
        if path.is_absolute():
            raise DiscoveryError("Channel folder paths must be relative to the root")
        try:
            folder = (root / path).resolve(strict=True)
            folder.relative_to(root)
        except (OSError, ValueError) as error:
            raise DiscoveryError(
                "A channel folder is missing or outside the root"
            ) from error
        if not folder.is_dir():
            raise DiscoveryError("A configured channel path is not a directory")
        if any(
            folder == existing
            or folder.is_relative_to(existing)
            or existing.is_relative_to(folder)
            for existing in seen
        ):
            raise DiscoveryError("Channel folders must not overlap")
        seen.add(folder)
        resolved[channel] = folder
    return resolved


def parse_filename_time(stem: str, time_format: str | None, timezone: str):
    """Return an absolute filename time, or a reason it needs operator input."""
    if not time_format:
        return None, "filename_time_format is not configured"
    try:
        local = datetime.strptime(stem, time_format)
        zone = ZoneInfo(timezone)
    except (ValueError, TypeError, KeyError) as error:
        return None, f"filename does not match configured time format: {error}"
    first = local.replace(tzinfo=zone, fold=0)
    second = local.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        return None, "filename time is ambiguous during a daylight saving transition"
    utc = first.astimezone(UTC)
    if utc.astimezone(zone).replace(tzinfo=None) != local:
        return None, "filename time does not exist in the configured time zone"
    return utc, None


def check_channel_path(root: Path, path: Path, channel: str, settings: dict):
    """Check logical camera keys or the physical folder used by older sources."""
    folders = settings.get("channel_paths", {})
    if channel not in folders:
        raise DiscoveryError("Channel has no configured archive mapping")
    if settings.get("guided_setup"):
        from app.storage.guided_archive import camera_folder

        if camera_folder(path.relative_to(root)) != channel:
            raise DiscoveryError("File belongs to another camera folder")
    else:
        directory = channel_directories(root, {channel: folders[channel]})[channel]
        path.relative_to(directory)


def scan_folder(
    root: str,
    channel_paths: dict[str, str],
    timezone: str,
    time_format: str | None,
    limit: int = 1000,
    allowed_root: str | None = None,
    after_channel: str | None = None,
    after_path: str | None = None,
) -> dict[str, Any]:
    """List video candidates without opening, hashing, copying, or modifying them."""
    if not 1 <= limit <= 5000:
        raise DiscoveryError("Scan limit must be between 1 and 5000")
    if (after_channel is None) != (after_path is None):
        raise DiscoveryError("Both scan cursor fields must be supplied together")
    base = configured_root(root, allowed_root)
    folders = channel_directories(base, channel_paths)
    candidates = []
    issues = []
    cursor_found = after_channel is None
    has_more = False
    for channel, folder in sorted(folders.items()):
        for current, directories, files in os.walk(folder, followlinks=False):
            directories[:] = [
                name for name in directories if not (Path(current) / name).is_symlink()
            ]
            directories.sort()
            for name in sorted(files):
                path = Path(current) / name
                if path.is_symlink() or path.suffix.lower() not in VIDEO_EXTENSIONS:
                    continue
                try:
                    stat = path.stat(follow_symlinks=False)
                    path.resolve(strict=True).relative_to(base)
                except (OSError, ValueError):
                    issues.append(
                        {
                            "channel": channel,
                            "file": name,
                            "reason": "unreadable or outside root",
                        }
                    )
                    continue
                relative = path.relative_to(base).as_posix()
                if not cursor_found:
                    if channel == after_channel and relative == after_path:
                        cursor_found = True
                    continue
                started, reason = parse_filename_time(path.stem, time_format, timezone)
                candidates.append(
                    {
                        "channel": channel,
                        "relative_path": relative,
                        "bytes": stat.st_size,
                        "modified_ns": str(stat.st_mtime_ns),
                        "starts_at": started.isoformat() if started else None,
                        "time_issue": reason,
                    }
                )
                if len(candidates) > limit:
                    candidates.pop()
                    has_more = True
                    break
            if has_more:
                break
        if has_more:
            break
    if not cursor_found:
        raise DiscoveryError("Scan cursor no longer exists; start a new scan")
    next_cursor = (
        {"channel": candidates[-1]["channel"], "path": candidates[-1]["relative_path"]}
        if has_more and candidates
        else None
    )
    return {
        "root_available": True,
        "channels_scanned": len(folders),
        "candidate_count": len(candidates),
        "returned_count": len(candidates),
        "truncated": has_more,
        "next_cursor": next_cursor,
        "candidates": candidates,
        "issues": issues,
    }


def safe_candidate(
    root: str, relative_path: str, allowed_root: str | None = None
) -> tuple[Path, Path]:
    base = configured_root(root, allowed_root)
    return base, candidate_under_root(base, relative_path)


def candidate_under_root(base: Path, relative_path: str) -> Path:
    """Check one file beneath a canonical directory returned by configured_root."""
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise DiscoveryError("Candidate path must remain inside the configured root")
    try:
        path = (base / relative).resolve(strict=True)
        path.relative_to(base)
    except (OSError, ValueError) as error:
        raise DiscoveryError(
            "Candidate is unavailable or outside the configured root"
        ) from error
    if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
        raise DiscoveryError("Candidate is not a supported video file")
    return path


def _fingerprint(path: Path, size: int) -> str:
    """Overlap high-latency mount reads, feeding SHA-256 in exact file order."""
    digest = hashlib.sha256()
    block = 1024 * 1024
    width = 8
    with path.open("rb") as file:
        if size < width * block or not hasattr(os, "pread"):
            for data in iter(lambda: file.read(block), b""):
                digest.update(data)
            return digest.hexdigest()

        def read_at(offset: int) -> bytes:
            length = min(block, size - offset)
            data = os.pread(file.fileno(), length, offset)
            if len(data) != length:
                raise DiscoveryError(
                    "Incomplete recording read. Check the drive and scan again."
                )
            return data

        # map preserves order. Limit submitted work even for multi-hour files.
        with ThreadPoolExecutor(max_workers=width) as pool:
            for start in range(0, size, width * block):
                offsets = range(start, min(size, start + width * block), block)
                for data in pool.map(read_at, offsets):
                    digest.update(data)
    return digest.hexdigest()


def inspect_video(
    root: str, relative_path: str, allowed_root: str | None = None
) -> dict[str, Any]:
    """Hash and probe one selected file, rejecting changes during inspection."""
    base, path = safe_candidate(root, relative_path, allowed_root)
    before = path.stat()
    fingerprint = _fingerprint(path, before.st_size)

    try:
        import av

        with av.open(str(path), mode="r") as container:
            stream = next(
                (item for item in container.streams if item.type == "video"), None
            )
            if stream is None:
                raise DiscoveryError("File contains no video stream")
            if container.duration is not None:
                duration_us = int(container.duration)
            elif stream.duration is not None and stream.time_base is not None:
                duration_us = int(stream.duration * stream.time_base * 1_000_000)
            else:
                raise DiscoveryError("Video duration is unavailable")
            if duration_us <= 0 or stream.time_base is None:
                raise DiscoveryError("Video duration or time base is invalid")
            metadata = {
                "codec": stream.codec_context.name,
                "width": stream.codec_context.width,
                "height": stream.codec_context.height,
                "time_base_num": stream.time_base.numerator,
                "time_base_den": stream.time_base.denominator,
                "fps": str(stream.average_rate) if stream.average_rate else None,
            }
    except DiscoveryError:
        raise
    except Exception as error:
        raise DiscoveryError(
            "Video could not be opened by the installed decoder"
        ) from error

    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise DiscoveryError("File changed while it was being inspected; scan again")
    return {
        "relative_path": path.relative_to(base).as_posix(),
        "fingerprint": fingerprint,
        "bytes": after.st_size,
        "modified_ns": after.st_mtime_ns,
        "duration_us": duration_us,
        **metadata,
    }


def preview_video(
    root: str, relative_path: str, allowed_root: str | None = None
) -> dict[str, Any]:
    """Decode only the first frame and return compact preview metadata."""
    base, path = safe_candidate(root, relative_path, allowed_root)
    before = path.stat()
    try:
        import av

        with av.open(str(path), mode="r") as container:
            stream = next(
                (item for item in container.streams if item.type == "video"), None
            )
            if stream is None:
                raise DiscoveryError("File contains no video stream")
            frame = next(container.decode(stream), None)
            if frame is None:
                raise DiscoveryError("No decodable video frame was found")
            image = frame.to_image()
            image.thumbnail((480, 270))
            output = io.BytesIO()
            image.save(output, format="JPEG", quality=72, optimize=True)
            if container.duration is not None:
                duration_us = int(container.duration)
            elif stream.duration is not None and stream.time_base is not None:
                duration_us = int(stream.duration * stream.time_base * 1_000_000)
            else:
                duration_us = None
            metadata = {
                "codec": stream.codec_context.name,
                "width": stream.codec_context.width,
                "height": stream.codec_context.height,
                "duration_us": duration_us,
            }
    except DiscoveryError:
        raise
    except Exception as error:
        raise DiscoveryError("Video preview could not be decoded") from error
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise DiscoveryError("File changed during preview; scan again")
    return {
        "relative_path": path.relative_to(base).as_posix(),
        **metadata,
        "jpeg_base64": base64.b64encode(output.getvalue()).decode("ascii"),
    }
