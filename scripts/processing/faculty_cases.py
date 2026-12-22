"""Prepare private, score-only examples. Keep reserved pixels in memory."""

import argparse
import csv
import io
import json
from collections import defaultdict
from pathlib import Path

from app.association.resolve import MARGIN
from app.reid.registry import build, digest, fingerprint, resolve
from PIL import Image

PILOT = Path("artifacts/scout/pilot.csv")


def prepare(root):
    if (
        digest(PILOT)
        != "5127cf798669621f6fe73c125aa7e57205727b75faa8e600b92711c731733eaf"
    ):
        raise ValueError("Unverified split")
    groups = defaultdict(list)
    with PILOT.open() as stream:
        for row in csv.DictReader(stream):
            if row["split"] == "faculty":
                if not 11400 <= int(row["frame"]) < 12000:
                    raise ValueError("Invalid faculty window")
                groups[row["pid"], int(row["camera"])].append(row)
    items = []
    crops = []
    for (pid, cam), rows in groups.items():
        for i in sorted({len(rows) // 4, len(rows) // 2, 3 * len(rows) // 4}):
            row = rows[i]
            frame = int(row["frame"])
            x, y, w, h = [int(row[k]) for k in ("x", "y", "w", "h")]
            buf = io.BytesIO()
            with Image.open(
                root / f"images/sequence_1/cam_{cam}/image_{frame}.jpg"
            ) as image:
                image.crop((x, y, x + w, y + h)).save(buf, format="PNG")
            crops.append(buf)
            items.append((pid, cam, frame))
    cfg = resolve()
    features = build(cfg).encode(crops)
    cases = {}
    for (pid, cam, frame), scores in zip(items, features @ features.T, strict=True):
        # Rank every other-camera sample before looking up reference correctness.
        ranked = sorted(
            [
                (float(v), c, f, p)
                for v, (p, c, f) in zip(scores, items, strict=True)
                if c != cam
            ],
            reverse=True,
        )
        if not any(r[3] == pid for r in ranked) or len(ranked) < 2:
            continue
        gap = ranked[0][0] - ranked[1][0]
        kind = (
            "Ambiguous"
            if gap / 2 < MARGIN and ranked[0][3] != ranked[1][3]
            else "Success" if ranked[0][3] == pid else "Failure"
        )
        if kind == "Success" and gap / 2 < MARGIN:
            continue
        cases.setdefault(
            kind,
            dict(
                camera=cam,
                frame=frame,
                gap=gap,
                ranking=[
                    dict(camera=c, frame=f, cosine=v, correct=p == pid)
                    for v, c, f, p in ranked[:5]
                ],
            ),
        )
    folder = Path("artifacts/replay")
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "cases.json").write_text(
        json.dumps(dict(model=fingerprint(cfg), samples=len(items), cases=cases))
    )
    print(len(items), list(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    prepare(parser.parse_args().root)
