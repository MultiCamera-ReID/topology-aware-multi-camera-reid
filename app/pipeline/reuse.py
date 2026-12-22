"""Checks for comparisons using exactly the same selected track observations."""

import hashlib
import json

from app.pipeline.verify import lines
from app.reid.registry import digest

TABLES = ("detections.jsonl", "tracklets.jsonl", "observations.jsonl")


def crop_digest(root):
    checksum = hashlib.sha256()
    for row in lines(root / "observations.jsonl"):
        checksum.update(bytes.fromhex(digest(root / row["path"])))
    return checksum.hexdigest()


def check_parent(source, run, hashes, parent_id):
    if any(digest(source / name) != value for name, value in hashes.items()) or any(
        digest(run / name) != hashes[name] for name in TABLES
    ):
        raise ValueError("Changed tracking evidence")
    original = json.loads((source / "manifest.json").read_bytes())
    crops = crop_digest(source)
    child = json.loads((run / "manifest.json").read_bytes())
    if (
        child.pop("reuse", None) != dict(parent_id=parent_id, crops_sha256=crops)
        or crop_digest(run) != crops
        or child != dict(original, encoder=child["encoder"])
    ):
        raise ValueError("Changed crops or provenance")
