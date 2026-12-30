"""Interpret the supported folder layouts for guided archive sources."""

import os
import re
import time
from datetime import datetime
from itertools import islice
from pathlib import Path

from app.storage.discovery import VIDEO_EXTENSIONS, DiscoveryError, parse_filename_time

DATE_FOLDER = re.compile(r"(?:20\d{2}-\d{2}-\d{2}|20\d{6})$")
COMMON_FORMATS = (
    "%Y%m%d%H%M%S",
    "%Y%m%d-%H%M%S",
    "%Y%m%d_%H%M%S",
    "%Y-%m-%d_%H-%M-%S",
    "%Y-%m-%dT%H-%M-%S",
    "%Y-%m-%d_%H%M%S",
    "%H%M%S",
    "%H-%M-%S",
)


def split_folders(relative: Path):
    parts = relative.parts[:-1]
    camera = []
    dates = []
    index = 0
    while index < len(parts):
        part = parts[index]
        if DATE_FOLDER.fullmatch(part):
            dates.append(part.replace("-", ""))
        elif (
            index + 2 < len(parts)
            and re.fullmatch(r"20\d{2}", part)
            and all(
                re.fullmatch(r"\d{2}", item) for item in parts[index + 1 : index + 3]
            )
        ):
            dates.append("".join(parts[index : index + 3]))
            index += 2
        else:
            camera.append(part)
        index += 1
    return camera, dates


def camera_folder(relative: Path) -> str | None:
    parts, _ = split_folders(relative)
    folder = "/".join(parts)
    if not folder or len(folder) > 100 or any(ord(ch) < 32 for ch in folder):
        return None
    return folder


MISSING_TIMESTAMP = "No start time found. Enter when this video started."
MISSING_DATE = "A time-only filename needs a dated folder."


def recording_time(relative: Path, time_format: str, zone: str):
    try:
        dates = {
            datetime.strptime(value, "%Y%m%d").date()
            for value in split_folders(relative)[1]
        }
    except ValueError:
        return None, "Invalid calendar date in folder name."
    if len(dates) > 1:
        return None, "Conflicting dates in the folder path."
    if time_format == "auto":
        # Strip only an identifiable camera prefix, never arbitrary trailing
        # fields (which could be an end time or a timezone offset).
        stem = re.sub(
            r"^(?:cam(?:era)?|ch(?:annel)?)[_-]?\d+[_-](?=20\d{2})",
            "",
            relative.stem,
            flags=re.IGNORECASE,
        )
        if stem != relative.stem:
            relative = relative.with_name(stem + relative.suffix)
        for pattern in COMMON_FORMATS:
            # An exact round trip prevents accepting partial numeric fields.
            try:
                value = datetime.strptime(relative.stem, pattern)
            except ValueError:
                continue
            if value.strftime(pattern) == relative.stem:
                return recording_time(relative, pattern, zone)
        if re.fullmatch(r"20\d{2}[-_\dT]{10,15}", relative.stem):
            return None, "Invalid recording timestamp. Check the date and time."
        if dates:
            return None, "Check the start time against the date in the folder."
        return None, MISSING_TIMESTAMP
    if "%Y" in time_format or "%y" in time_format:
        start, issue = parse_filename_time(relative.stem, time_format, zone)
        if (
            start
            and dates
            and datetime.strptime(relative.stem, time_format).date() not in dates
        ):
            return None, "Folder and filename dates disagree. Confirm the actual start."
        return start, issue
    if len(dates) != 1:
        return None, MISSING_DATE
    day = dates.pop().isoformat()
    return parse_filename_time(
        day + "/" + relative.stem, "%Y-%m-%d/" + time_format, zone
    )


def candidates(root: Path, after: str | None = None, *, issues=None):
    """Walk entries in path-component order, including after a removed cursor."""
    cursor = Path(after).parts if after else ()

    def visit(directory: Path):
        prefix = directory.relative_to(root).parts
        if cursor and prefix < cursor[: len(prefix)]:
            return
        try:
            with os.scandir(directory) as entries:
                ordered = sorted(entries, key=lambda entry: entry.name)
        except OSError as error:
            if issues is None or directory == root:
                raise DiscoveryError(
                    "Cannot read the archive folder or share."
                ) from error
            issues.append(
                {
                    "path": directory.relative_to(root).as_posix(),
                    "reason": "Cannot read folder",
                }
            )
            return
        for entry in ordered:
            relative = Path(*prefix, entry.name)
            try:
                if entry.is_dir(follow_symlinks=False):
                    yield from visit(Path(entry.path))
                elif relative.parts > cursor and entry.is_file(follow_symlinks=False):
                    if relative.suffix.lower() in VIDEO_EXTENSIONS:
                        yield relative, entry.stat(follow_symlinks=False)
            except OSError:
                if issues is not None:
                    issues.append(
                        {"path": relative.as_posix(), "reason": "Cannot read file"}
                    )

    yield from visit(root)


QUIET_SECONDS = 60


def is_settling(modified_ns):
    return time.time_ns() - int(modified_ns) < QUIET_SECONDS * 10**9


def scan_page(root, time_format, zone, after, limit):
    issues = []
    page = list(islice(candidates(root, after, issues=issues), limit + 1))
    files = []
    for relative, stat in page[:limit]:
        folder = camera_folder(relative)
        starts_at, issue = recording_time(relative, time_format, zone)
        files.append(
            {
                "folder": folder,
                "relative_path": relative.as_posix(),
                "starts_at": starts_at,
                "issue": issue if folder else "No camera folder found.",
                "observed_bytes": stat.st_size,
                "observed_modified_ns": str(stat.st_mtime_ns),
                "settling": is_settling(stat.st_mtime_ns),
            }
        )
    next_path = files[-1]["relative_path"] if len(page) > limit else None
    return files, next_path, issues
