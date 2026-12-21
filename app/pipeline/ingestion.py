"""Sequential readers. Missing inputs remain gaps on the original clock."""

import json
from pathlib import Path

import cv2
import numpy as np

from app.core.contracts import Frame


class ScoutReader:
    def __init__(self, root, sequence):
        self.root = Path(root)
        self.sequence = sequence
        self.clock = json.loads(
            (self.root / f"timestamps/timestamps_sequence_{sequence}.json").read_bytes()
        )
        self.origin = min(v for v in self.clock["0"].values() if v is not None)
        self.devices = {}

    def device(self, cam):
        if self.sequence == 2:
            return f"cam{cam}"
        if cam not in self.devices:
            cal = json.loads((self.root / f"calibrations/cam_{cam}.json").read_bytes())
            self.devices[cam] = cal["view_id"].split("_")[0]
        return self.devices[cam]

    def frames(self, cam, start, end, only=None):
        folder = self.root / f"images/sequence_{self.sequence}/cam_{cam}"
        if not folder.is_dir():
            raise FileNotFoundError(folder)
        device = self.device(cam)
        for i in range(start, end) if only is None else sorted(only):
            seconds = self.clock.get(str(i), {}).get(device)
            us = (
                round((seconds - self.origin) * 1e6)
                if seconds is not None and np.isfinite(seconds)
                else None
            )
            path = folder / f"image_{i}.jpg"
            try:
                image = cv2.imread(str(path)) if path.is_file() else None
            except cv2.error:
                image = None
            error = (
                "missing_or_corrupt"
                if image is None
                else "missing_time" if us is None else None
            )
            yield Frame(cam, i, us, image, error)


class VideoReader:
    def __init__(self, paths, offsets):
        self.paths = paths
        self.offsets = offsets

    def frames(self, cam, start, end, only=None):
        cap = cv2.VideoCapture(str(self.paths[cam]))
        try:
            if not cap.isOpened():
                raise ValueError("Cannot open video")
            fps = cap.get(cv2.CAP_PROP_FPS)
            previous = -1
            for i in range(end):
                ok, image = cap.read()
                if not ok:
                    raise ValueError(f"Premature video end or decode failure at {i}")
                pts = cap.get(cv2.CAP_PROP_POS_MSEC)
                error = None
                if not np.isfinite(pts) or pts <= previous:
                    if not fps > 0:
                        raise ValueError("Missing video timestamps and frame rate")
                    pts = previous + 1000 / fps if previous >= 0 else i * 1000 / fps
                    error = "fps_fallback"
                previous = pts
                if i >= start and (only is None or i in only):
                    yield Frame(
                        cam,
                        i,
                        round(pts * 1000) + self.offsets.get(cam, 0),
                        image,
                        error,
                    )
        finally:
            cap.release()
