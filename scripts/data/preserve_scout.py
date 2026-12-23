"""Preserve the project's eight-camera Sequence 1 subset on a private local disk."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GIB = 1024**3


def plan(source):
    inventory = json.loads((ROOT / "artifacts/scout/inventory.json").read_bytes())
    yield Path("README.md")
    yield Path("timestamps/timestamps_sequence_1.json")
    yield Path("annotations/raw/annotations_sequence_1_raw.json")
    for folder in ("calibrations", "meshes"):
        for path in sorted((source / folder).rglob("*")):
            if path.is_file():
                yield path.relative_to(source)
    for cam in range(8):
        info = inventory["sequence_1"]["cameras"][f"cam_{cam}"]
        label = Path(f"annotations/mot_format/sequence_1/cam_{cam}.txt")
        if digest(source / label) != info["mot_sha256"]:
            raise ValueError(f"Annotation mismatch for camera {cam}")
        yield label
        folder = Path(f"images/sequence_1/cam_{cam}")
        for frame in range(info["frames"]):
            yield folder / f"image_{frame}.jpg"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def preserve(src, dst):
    if dst.exists():
        if digest(src) != digest(dst):
            raise ValueError(f"Existing file differs. Keep it and inspect {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    checksum = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            with src.open("rb") as stream:
                while block := stream.read(1024**2):
                    out.write(block)
                    checksum.update(block)
            out.close()
            if digest(temp) != checksum.hexdigest():
                raise ValueError(f"Copy verification failed for {src}")
            temp.rename(dst)
        finally:
            out.close()
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("G:/SCOUT_DATASET/scout"))
    parser.add_argument("--destination", type=Path, default=Path.home() / "SCOUT_local")
    parser.add_argument("--copy", action="store_true", help="Copy and verify the files")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    dest = args.destination.resolve()
    if dest.drive == source.drive or dest.is_relative_to(ROOT):
        parser.error("Choose another drive outside the repository.")
    for name in ("mesh.ply", "mesh_ground_only.ply"):
        (source / "meshes" / name).resolve(strict=True)
    for cam in range(8):
        (source / "calibrations" / f"cam_{cam}.json").resolve(strict=True)
    files = list(plan(source))
    frames = sum(f.suffix == ".jpg" and f.parts[0] == "images" for f in files)
    free = shutil.disk_usage(dest.anchor).free
    print(f"{frames:,} frames, {len(files):,} files. Destination {dest}", flush=True)
    print(f"{free / GIB:.1f} GiB available", flush=True)
    if not args.copy:
        print("Plan only. Use --copy to copy and verify all files.")
        return
    for i, rel in enumerate(files, 1):
        if i == 1 or i % 500 == 0:
            if shutil.disk_usage(dest.anchor).free < 10 * GIB:
                raise OSError("Less than 10 GiB free. Stopping before disk fills.")
            print(f"Checking {i:,}/{len(files):,}  {rel}", flush=True)
        preserve(source / rel, dest / rel)
    print(f"VERIFIED {len(files):,} files including {frames:,} frames in {dest}")


if __name__ == "__main__":
    main()
