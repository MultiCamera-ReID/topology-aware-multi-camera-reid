"""Choose independent quality maxima in temporal bins, then decode once per frame."""

from collections import defaultdict
from math import ceil, floor

import cv2
import numpy as np

from app.core.contracts import Observation


def select(track, cfg, folder):
    candidates = []
    for item in track.observations:
        x, y, r, b = item.detection.box
        left, top = max(0, floor(x)), max(0, floor(y))
        right, bottom = min(item.width, ceil(r)), min(item.height, ceil(b))
        if right - left < cfg["min_width"] or bottom - top < cfg["min_height"]:
            continue
        visibility = (
            (min(r, item.width) - max(0, x))
            * (min(b, item.height) - max(0, y))
            / ((r - x) * (b - y))
        )
        size = min(1, (bottom - top) / 256)
        quality = item.detection.confidence * visibility * size**0.5
        candidates.append(
            Observation(
                track.key,
                item.frame,
                item.timestamp_us,
                (left, top, right, bottom),
                quality,
                folder / f"{track.key}-{item.frame}.png",
            )
        )
    if not candidates:
        return []
    candidates.sort(key=lambda o: o.frame)
    n = min(len(candidates), cfg["max_samples"])
    return [
        max(part, key=lambda o: (o.quality, -o.frame))
        for part in np.array_split(candidates, n)
    ]


def extract(reader, cam, start, end, tracks, cfg, folder):
    selected = defaultdict(list)
    for track in tracks:
        for obs in select(track, cfg, folder):
            selected[obs.frame].append(obs)
    count = 0
    if selected:
        for frame in reader.frames(cam, start, end, only=selected):
            if frame.image is None:
                raise ValueError(f"Missing selected frame {cam}/{frame.index}")
            for obs in selected[frame.index]:
                x, y, r, b = obs.box
                if not cv2.imwrite(str(obs.path), frame.image[y:b, x:r]):
                    raise OSError(obs.path)
                count += 1
    result = [obs for group in selected.values() for obs in group]
    if len(result) != count:
        raise ValueError("Incomplete second pass")
    return result
