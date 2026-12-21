"""Generate an offline, private tracklet review from a verified run."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from app.pipeline.verify import lines, verify


def render(out):
    status = verify(out)
    manifest = json.loads((out / "manifest.json").read_bytes())
    crops = defaultdict(list)
    for row in lines(out / "observations.jsonl"):
        crops[row["key"]].append(row)
    tracks = []
    for row in lines(out / "tracklets.jsonl"):
        items = row["observations"]
        tracks.append(
            dict(
                key=row["key"],
                camera=row["camera"],
                local=row["local_id"],
                start=items[0]["frame"],
                end=items[-1]["frame"],
                length=len(items),
                samples=sorted(crops[row["key"]], key=lambda x: x["frame"]),
            )
        )
    metrics = json.loads((out / "evaluation.json").read_bytes())
    report = dict(
        counts=status, cameras=manifest["cameras"], tracks=tracks, metrics=metrics
    )
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    (out / "review.html").write_text(
        template.replace("/*DATA*/", json.dumps(report).replace("<", r"\u003c")),
        encoding="utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    render(parser.parse_args().folder)
