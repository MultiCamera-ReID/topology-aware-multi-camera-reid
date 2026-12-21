"""One ByteTrack instance per sequentially processed camera stream."""

from types import SimpleNamespace

import numpy as np

from app.core.contracts import Detection, Tracklet, TrackObservation


class Tracker:
    def __init__(self, cam, scope, params):
        from ultralytics.trackers.byte_tracker import BYTETracker

        self.tracker = BYTETracker(SimpleNamespace(**params))
        self.cam = cam
        self.scope = scope
        self.tracks = {}
        self.last = None

    def update(self, frame, detections):
        from ultralytics.engine.results import Boxes

        if frame.camera != self.cam or (
            self.last is not None and frame.index != self.last + 1
        ):
            raise ValueError("Camera or frame order mismatch")
        self.last = frame.index
        h, w = frame.image.shape[:2] if frame.image is not None else (1, 1)
        data = np.asarray(
            [(*d.box, d.confidence, 0) for d in detections], dtype=np.float32
        ).reshape(-1, 6)
        rows = self.tracker.update(Boxes(data, (h, w)))
        for row in rows.tolist():
            x, y, r, b, tid, score = row[:6]
            if x >= r or y >= b:
                continue
            tid = int(tid)
            key = f"{self.scope}-c{self.cam}-t{tid}"
            track = self.tracks.setdefault(tid, Tracklet(key, self.cam, tid))
            track.observations.append(
                TrackObservation(
                    frame.index,
                    frame.timestamp_us,
                    Detection((x, y, r, b), score),
                    w,
                    h,
                )
            )
