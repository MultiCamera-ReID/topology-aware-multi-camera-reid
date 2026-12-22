"""Assemble a private Linux training kit from the verified SCOUT pilot."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.training.package_scout import digest, package


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / "scout-gpu.zip"
    guide = Path("docs/guides/clipreid_gpu_walkthrough.md")
    launcher = Path("scripts/training/scout_gpu.sh")
    with TemporaryDirectory(dir=destination) as tmp:
        folder = Path(tmp) / "kit"
        package(folder)
        for source, name in ((guide, "START_HERE.md"), (launcher, launcher.name)):
            (folder / name).write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))
        manifest = folder / "SHA256SUMS"
        manifest.write_text(
            "".join(
                f"{digest(p)}  {p.name}\n"
                for p in sorted(folder.iterdir())
                if p != manifest
            ),
            newline="\n",
        )
        archive = Path(tmp) / output.name
        with ZipFile(archive, "x") as kit:
            for path in sorted(folder.iterdir()):
                kit.write(path, path.name)
        with ZipFile(archive) as kit:
            if kit.testzip():
                raise ValueError("Invalid training archive")
        checksum = digest(archive)
        archive.replace(output)
        (destination / "START_HERE.md").write_bytes(
            (folder / "START_HERE.md").read_bytes()
        )
        output.with_suffix(".zip.sha256").write_text(
            f"{checksum}  {output.name}\n", newline="\n"
        )
    print(output, output.stat().st_size, checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("artifacts/gpu-kit"))
    build(parser.parse_args().output)
