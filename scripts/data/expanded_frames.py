"""Parallel verified copy of the project footage and a two-minute demo."""

import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.data.expanded_metadata import ARCH, DST, INV, SRC
from scripts.data.expanded_plan import DEMO_CAMS, DEMO_END, DEMO_START
from scripts.data.preserve_scout import GIB, digest, preserve


def copy(rel):
    source = SRC / rel
    path = DST / rel
    preserve(source, path)
    if path.stat().st_size == 0:
        raise ValueError(path)
    return digest(path)


def main():
    output = ARCH / "frames"
    output.mkdir(exist_ok=True, parents=True)
    with ThreadPoolExecutor(max_workers=12) as pool:
        for seq, cams in [(1, [7, 6, 5, 4, 3, 2, 1, 0]), (2, DEMO_CAMS)]:
            for cam in cams:
                folder = f"images/sequence_{seq}/cam_{cam}"
                n = INV[f"sequence_{seq}"]["cameras"][f"cam_{cam}"]["frames"]
                indices = range(n) if seq == 1 else range(DEMO_START, DEMO_END)
                log = output / f"seq{seq}_cam{cam}.sha256"
                hashes = []
                for i in range(0, len(indices), 500):
                    if shutil.disk_usage(DST).free < 15 * GIB:
                        raise OSError("Low local space")
                    files = [
                        Path(folder) / f"image_{j}.jpg" for j in indices[i : i + 500]
                    ]
                    for path, h in zip(files, pool.map(copy, files), strict=True):
                        hashes.append(f"{h}  {path.as_posix()}\n")
                    print(seq, cam, len(hashes), flush=True)
                log.write_text("".join(hashes), encoding="ascii")
                print("VERIFIED", seq, cam, len(hashes), flush=True)


if __name__ == "__main__":
    main()
