"""Runtime data never includes reference identities."""

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Frame:
    camera: int
    index: int
    timestamp_us: int | None
    image: np.ndarray | None
    error: str | None = None


@dataclass(frozen=True)
class Detection:
    box: tuple[float, float, float, float]
    confidence: float

    def __post_init__(self):
        x, y, r, b = self.box
        if not (
            x < r
            and y < b
            and 0 <= self.confidence <= 1
            and np.isfinite(self.box).all()
        ):
            raise ValueError("Invalid detection")


@dataclass(frozen=True)
class TrackObservation:
    frame: int
    timestamp_us: int | None
    detection: Detection
    width: int
    height: int


@dataclass
class Tracklet:
    key: str
    camera: int
    local_id: int
    observations: list[TrackObservation] = field(default_factory=list)


@dataclass(frozen=True)
class Observation:
    key: str
    frame: int
    timestamp_us: int | None
    box: tuple[int, int, int, int]
    quality: float
    path: Path
