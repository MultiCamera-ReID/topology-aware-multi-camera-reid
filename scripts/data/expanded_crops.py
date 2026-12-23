"""Extract private lossless crops. Keep independent pools and source coordinates."""

import csv
import hashlib
import io
import shutil
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import cv2
import numpy as np
from PIL import Image
from scripts.data.expanded_metadata import ARCH, DST, SRC
from scripts.data.preserve_scout import GIB

cv2.setNumThreads(1)


def extract(item):
    frame, rows = item
    seq, cam = rows[0]["sequence"], rows[0]["camera"]
    rel = f"images/{seq}/cam_{cam}/image_{frame}.jpg"
    local = DST / rel
    path = (
        local if seq == "sequence_1" and int(cam) < 8 and local.is_file() else SRC / rel
    )
    content = path.read_bytes()
    checksum = hashlib.sha256(content).hexdigest()
    im = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if im is None or im.shape[:2] != (1080, 1920):
        raise ValueError(rel)
    out = []
    for r in rows:
        x, y, w, h = [int(r[k]) for k in ("x", "y", "w", "h")]
        crop = im[y : y + h, x : x + w]
        ok, encoded = cv2.imencode(".png", crop, [cv2.IMWRITE_PNG_COMPRESSION, 2])
        if not ok or crop.shape[:2] != (h, w):
            raise ValueError(rel)
        name = f"cam_{cam}/f{frame}_id{r['pid']}.png"
        buf = encoded.tobytes()
        out.append(
            (
                dict(
                    r,
                    path=name,
                    source_sha256=checksum,
                    sha256=hashlib.sha256(buf).hexdigest(),
                ),
                buf,
            )
        )
    return out


def validate(path):
    with ZipFile(path) as z:
        rows = list(csv.DictReader(io.StringIO(z.read("manifest.csv").decode())))
        if len(rows) + 1 != len(z.namelist()) or len({r["path"] for r in rows}) != len(
            rows
        ):
            raise ValueError(path)
        for row in rows:
            buf = z.read(row["path"])
            if hashlib.sha256(buf).hexdigest() != row["sha256"]:
                raise ValueError(row["path"])
            with Image.open(io.BytesIO(buf)) as im:
                if im.size != (int(row["w"]), int(row["h"])):
                    raise ValueError(row["path"])
                im.verify()
    return rows


def build(pool, role, cam, frames):
    folder = ARCH / role
    folder.mkdir(exist_ok=True)
    archive = folder / f"cam_{cam}.zip"
    temp = archive.with_suffix(".partial")
    if not archive.exists():
        with ZipFile(temp, "w") as z:
            manifest = io.StringIO()
            writer = None
            batch = sorted(frames.items())
            for i in range(0, len(batch), 128):
                if shutil.disk_usage(DST).free < 20 * GIB:
                    raise OSError("Low disk space")
                for images in pool.map(extract, batch[i : i + 128]):
                    for row, data in images:
                        if writer is None:
                            writer = csv.DictWriter(manifest, fieldnames=list(row))
                            writer.writeheader()
                        writer.writerow(row)
                        z.writestr(row["path"], data)
            z.writestr("manifest.csv", manifest.getvalue())
        validate(temp)
        temp.rename(archive)
    else:
        validate(archive)
    print(
        "VERIFIED",
        role,
        cam,
        len(frames),
        "frames",
        sum(map(len, frames.values())),
        "crops",
        flush=True,
    )


def main():
    work = []
    for role in ["train_candidates", "evaluation_only"]:
        cameras = defaultdict(lambda: defaultdict(list))
        with (ARCH / f"{role}.plan.csv").open() as stream:
            for row in csv.DictReader(stream):
                cameras[int(row["camera"])][int(row["frame"])].append(row)
        for cam, frames in cameras.items():
            work.append((role, cam, frames))
    work.sort(
        key=lambda t: (
            t[0] == "train_candidates" and t[1] < 8,
            t[0] == "evaluation_only",
            t[1],
        )
    )
    print("Source frames", sum(len(t[2]) for t in work), flush=True)
    with ThreadPoolExecutor(max_workers=10) as pool:
        for role, cam, frames in work:
            build(pool, role, cam, frames)
    print("All crop packs verified", flush=True)


if __name__ == "__main__":
    main()
