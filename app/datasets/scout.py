"""SCOUT pilot adapter for CLIP-ReID's four-field ImageDataset interface."""

import csv
import hashlib
from collections import defaultdict
from pathlib import Path


class ScoutDevelopment:
    def __init__(self, root, *, validation_only=False):
        root = Path(root)
        ids = {}
        hashes = set()
        records = defaultdict(list)
        with (root / "development.csv").open() as stream:
            for row in csv.DictReader(stream):
                split = row["split"]
                pid = int(row["pid"])
                cam = int(row["camera"])
                if split not in {"train", "validation"}:
                    raise ValueError("Unexpected partition")
                if ids.setdefault(pid, split) != split:
                    raise ValueError("Identity leakage")
                if validation_only and split == "train":
                    continue
                path = (root / row["path"]).resolve()
                if not path.is_relative_to(root.resolve()):
                    raise ValueError("Crop outside dataset")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != row["sha256"] or digest in hashes:
                    raise ValueError("Duplicate or corrupt crop")
                hashes.add(digest)
                records[split, pid, cam].append((int(row["frame"]), path))
        self.label_map = {
            p: i
            for i, p in enumerate(sorted(p for p, s in ids.items() if s == "train"))
        }
        self.train = []
        self.gallery = []
        self.query = []
        for (split, pid, cam), items in sorted(records.items()):
            for i, (_, path) in enumerate(sorted(items)):
                if split == "train":
                    self.train.append((str(path), self.label_map[pid], cam, 0))
                else:
                    target = self.query if i == 0 else self.gallery
                    target.append((str(path), pid, cam, 0))
        if (not validation_only and not self.train) or not self.query:
            raise ValueError("Empty training or validation partition")
        gallery_views = defaultdict(set)
        for _, pid, cam, _ in self.gallery:
            gallery_views[pid].add(cam)
        for _, pid, cam, _ in self.query:
            if not gallery_views[pid] - {cam}:
                raise ValueError("Query lacks a cross-camera positive")
        self.num_train_pids = len(self.label_map)
        self.num_train_cams = len({item[2] for item in self.train})
        self.num_train_vids = 1


def register():
    """Register after placing the pinned reference checkout on sys.path."""
    from datasets import make_dataloader_clipreid

    make_dataloader_clipreid.__factory["scout"] = ScoutDevelopment
