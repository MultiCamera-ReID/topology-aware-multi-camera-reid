"""Offline audit of expanded pools and backed-up training kit. No SSD required."""

import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from zipfile import ZipFile

from scripts.data.expanded_metadata import ARCH, DST, INV
from scripts.data.expanded_plan import CUT, DEMO_START
from scripts.data.preserve_scout import digest


def require(ok, message):
    if not ok:
        raise ValueError(message)


def kit():
    folder = ARCH / "gpu-kit"
    checksum = (folder / "scout-gpu.zip.sha256").read_text().split()[0]
    path = folder / "scout-gpu.zip"
    require(checksum == digest(path), "GPU package checksum")
    with ZipFile(path) as z:
        for line in z.read("SHA256SUMS").decode().splitlines():
            expected, name = line.split()
            require(expected == hashlib.sha256(z.read(name)).hexdigest(), name)
        with ZipFile(io.BytesIO(z.read("clipreid-runner.zip"))) as runner:
            data = runner.read("artifacts/scout/development.csv")
            require(
                data == (ARCH / "scout/development.csv").read_bytes(),
                "Training manifest",
            )
        rows = list(csv.DictReader(io.StringIO(data.decode())))
        require(
            Counter(r["split"] for r in rows) == {"train": 4560, "validation": 561},
            "Split counts",
        )
        for split in ("train", "validation"):
            with ZipFile(io.BytesIO(z.read(f"scout-{split}.zip"))) as crops:
                for row in rows:
                    if row["split"] == split:
                        buf = crops.read("artifacts/scout/" + row["path"])
                        require(
                            hashlib.sha256(buf).hexdigest() == row["sha256"],
                            row["path"],
                        )
    return dict(train=4560, validation=561, sha256=checksum)


def audit(role, seq):
    cameras = INV[seq]["cameras"]
    counts = Counter()
    seen = set()
    duplicate = 0
    pids = defaultdict(set)
    groups = Counter()
    with (ARCH / f"{role}.plan.csv").open() as f:
        planned = csv.DictReader(f)
        keys = planned.fieldnames
        expected = Counter(tuple(r[k] for k in keys) for r in planned)
    output = ARCH / f"{role}.csv"
    tmp = output.with_suffix(".tmp")
    with tmp.open("w", newline="") as out:
        writer = csv.DictWriter(
            out, fieldnames=[*keys, "path", "source_sha256", "sha256", "archive"]
        )
        writer.writeheader()
        for cam in sorted(cameras):
            path = ARCH / role / (cam + ".zip")
            with ZipFile(path) as z:
                manifest = list(
                    csv.DictReader(io.StringIO(z.read("manifest.csv").decode()))
                )
                require(len(z.namelist()) == len(manifest) + 1, cam)
                for r in manifest:
                    stamp = tuple(r[k] for k in keys)
                    expected[stamp] -= 1
                    require(expected[stamp] == 0, "Unplanned crop")
                    require(
                        r["sequence"] == seq
                        and r["role"] == role
                        and cam == "cam_" + r["camera"],
                        "Incorrect source",
                    )
                    require(
                        int(r["frame"]) < (CUT if seq == "sequence_1" else DEMO_START),
                        "Reserved frame",
                    )
                    pid = int(r["pid"])
                    counts[cam] += 1
                    pids[pid].add(cam)
                    groups[pid, cam] += 1
                    h = hashlib.sha256(z.read(r["path"])).hexdigest()
                    require(h == r["sha256"], r["path"])
                    duplicate += int(h in seen)
                    seen.add(h)
                    writer.writerow(dict(r, archive=path.relative_to(ARCH).as_posix()))
            print("Audit", role, cam, counts[cam], flush=True)
    require(not any(expected.values()), "Missing records")
    require(set(counts) == set(cameras), "Missing camera")
    require(
        min(map(len, pids.values())) >= 2 and min(groups.values()) >= 3, "View count"
    )
    if seq == "sequence_1":
        with (ARCH / "scout/pilot.csv").open() as f:
            held = {int(r["pid"]) for r in csv.DictReader(f) if r["split"] != "train"}
        require(not held.intersection(pids), "Pilot holdout leakage")
    tmp.replace(output)
    return dict(
        images=sum(counts.values()), ids=len(pids), cameras=counts, duplicates=duplicate
    ), seen


def main():
    summary = {"original_kit": kit()}
    print("GPU kit passed", flush=True)
    for seq, data in INV.items():
        for cam, info in data["cameras"].items():
            path = DST / f"annotations/mot_format/{seq}/{cam}.txt"
            require(digest(path) == info["mot_sha256"], str(path))
    ann = json.loads((ARCH / "annotations_verified.json").read_bytes())
    require(
        digest(ARCH / "scout_annotations.tar.gz") == ann["sha256"], "Archive changed"
    )
    summary["annotations"] = ann
    summary["train_candidates"], train = audit("train_candidates", "sequence_1")
    summary["evaluation_only"], evaluation = audit("evaluation_only", "sequence_2")
    summary["shared_exact_images"] = len(train & evaluation)
    frames = json.loads((ARCH / "frames_verified.json").read_bytes())
    require(sum(item["frames"] for item in frames.values()) == 105280, "Frame count")
    summary["frames"] = frames
    summary["image_bytes"] = sum(item["bytes"] for item in frames.values())
    hashes = []
    for f in sorted(DST.rglob("*")):
        rel = f.relative_to(DST)
        if (
            rel.parts[0] == "images"
            or f.name in ("SHA256SUMS", "verified.json")
            or not f.is_file()
        ):
            continue
        require(f.suffix not in (".tmp", ".partial"), "Unfinished file " + str(f))
        hashes.append(f"{digest(f)}  {rel.as_posix()}\n")
    (ARCH / "SHA256SUMS").write_text("".join(hashes), encoding="utf8")
    (ARCH / "verified.json").write_text(json.dumps(summary, indent=2))
    print("OFFLINE AUDIT PASSED", flush=True)


if __name__ == "__main__":
    main()
