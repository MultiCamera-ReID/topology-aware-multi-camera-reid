"""Generate a private, offline journey inspector beside a completed association."""

import argparse
import json
import os
from pathlib import Path

from app.pipeline.verify import lines
from app.topology.geometry import digest


def render(folder, represented=False):
    report = json.loads((folder / "association.json").read_bytes())
    run = Path(report["run"])
    if digest(run / "observations.jsonl") != report["inputs"]["observations.jsonl"]:
        raise ValueError("Crops belong to another run")
    if represented:
        from app.identity.history import histories
        from scripts.processing.associate import inputs

        members = json.loads((folder / "memberships.json").read_bytes())["represented"]
        segments, crops, hashes = inputs(run)
        if hashes != report["inputs"]:
            raise ValueError("Changed run")
        histories(folder, segments, members, crops, variant="represented")
    items = list(
        lines(folder / ("represented.jsonl" if represented else "journeys.jsonl"))
    )
    for item in items:
        for crop in item["crops"]:
            path = (run / crop["path"]).resolve()
            if not path.is_relative_to((run / "crops").resolve()) or not path.is_file():
                raise ValueError("Invalid crop path")
            crop["path"] = Path(os.path.relpath(path, folder)).as_posix()
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    payload = json.dumps(items, separators=(",", ":")).replace("<", "\\u003c")
    if represented:
        template = template.replace(
            "Journey review", "Journey review / descriptors required"
        )
    (folder / ("represented.html" if represented else "review.html")).write_text(
        template.replace("__DATA__", payload), encoding="utf8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--represented", action="store_true")
    args = parser.parse_args()
    render(args.folder, args.represented)
