"""Check the complete local annotation archive against the SSD file inventory."""

import gzip
import hashlib
import json
import os
import tarfile
from pathlib import Path

from scripts.data.expanded_metadata import ARCH, DST, SRC
from scripts.data.preserve_scout import digest, preserve


def normalized(name):
    return name.replace("individual_format/sequence_1/", "individual_format/")


def main():
    path = ARCH / "scout_annotations.tar.gz"
    preserve(Path.home() / "Downloads" / path.name, path)
    for directory in ["calibrations", "meshes", "timestamps"]:
        for p in (SRC / directory).rglob("*"):
            if p.is_file():
                preserve(p, DST / p.relative_to(SRC))
    preserve(SRC / "README.md", DST / "README.md")
    sizes = {}
    for folder, _, _names in os.walk(SRC / "annotations"):
        prefix = Path(folder).relative_to(SRC).as_posix()
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.is_file():
                    sizes[normalized(prefix + "/" + entry.name)] = entry.stat().st_size
    print("SSD annotations", len(sizes), flush=True)
    count = 0
    differences = []
    extra = []
    with tarfile.open(path, "r|gz") as tar:
        for item in tar:
            if not item.isfile():
                continue
            key = normalized(item.name.lstrip("./"))
            size = sizes.pop(key, None)
            if size is None:
                extra.append(key)
            elif size != item.size:
                differences.append(key)
            if "/individual_format/" not in key:
                src = tar.extractfile(item)
                if hashlib.file_digest(src, "sha256").hexdigest() != digest(DST / key):
                    raise ValueError(key)
            count += 1
            if count % 100000 == 0:
                print("Checked", count, flush=True)
    print(
        "missing",
        len(sizes),
        list(sizes)[:2],
        "extra",
        len(extra),
        extra[:2],
        "mismatched",
        len(differences),
        differences[:2],
        flush=True,
    )
    if (
        sizes
        or count != 562391
        or any(
            not name.startswith("annotations/individual_format/sequence_2/")
            for name in extra + differences
        )
    ):
        raise ValueError("Archive coverage mismatch")
    for rel in differences:
        preserve(SRC / rel, ARCH / "ssd_variants" / rel)
    with gzip.open(path) as f:
        while f.read(1024**2):
            pass
    report = dict(
        files=count,
        individual=count - 51,
        archive_only=len(extra),
        ssd_variants=differences,
        sha256=digest(path),
        verified="gzip CRC, names, lengths, raw/COCO/MOT hashes",
    )
    (ARCH / "annotations_verified.json").write_text(json.dumps(report, indent=2))
    print("VERIFIED", report, flush=True)


if __name__ == "__main__":
    main()
