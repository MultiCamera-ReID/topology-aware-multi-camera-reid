"""Bounded camera processing. No labels or evaluator imports."""

import json
import time
from dataclasses import asdict
from itertools import islice

from app.processing.selection import extract
from app.reid.descriptor import aggregate


def write(stream, record):
    print(json.dumps(record, allow_nan=False, separators=(",", ":")), file=stream)


def process_camera(reader, cam, start, end, tracker, detector, cfg, out):
    started = time.perf_counter()
    frames = iter(reader.frames(cam, start, end))
    counts = dict(frames=0, missing=0, detections=0, errors=0)
    with (
        (out / "detections.jsonl").open("a") as stream,
        (out / "errors.jsonl").open("a") as errors,
    ):
        while batch := list(islice(frames, cfg["detector"]["batch"])):
            for frame, boxes in zip(batch, detector(batch), strict=True):
                counts["frames"] += 1
                counts["detections"] += len(boxes)
                counts["missing"] += int(frame.image is None)
                meta = dict(
                    camera=cam, frame=frame.index, timestamp_us=frame.timestamp_us
                )
                if frame.error:
                    counts["errors"] += 1
                    write(errors, dict(**meta, error=frame.error))
                tracker.update(frame, boxes)
                write(stream, dict(**meta, detections=[asdict(d) for d in boxes]))
            if counts["frames"] % 100 == 0:
                print(cam, counts, round(time.perf_counter() - started, 1), flush=True)
    if counts["frames"] != end - start or counts["missing"] == counts["frames"]:
        raise ValueError("Incomplete camera stream")
    tracks = list(tracker.tracks.values())
    observations = extract(
        reader, cam, start, end, tracks, cfg["selection"], out / "crops"
    )
    keys = {o.key for o in observations}
    with (out / "tracklets.jsonl").open("a") as stream:
        for t in tracks:
            write(
                stream,
                dict(
                    **asdict(t), exclusion=None if t.key in keys else "no_eligible_crop"
                ),
            )
    with (out / "observations.jsonl").open("a") as stream:
        for obs in observations:
            write(
                stream,
                dict(
                    asdict(obs),
                    path=obs.path.relative_to(out).as_posix(),
                    camera=cam,
                    reason="best_quality_in_time_bin",
                ),
            )
    counts.update(
        tracks=len(tracks),
        crops=len(observations),
        excluded=len(tracks) - len(keys),
        seconds=time.perf_counter() - started,
    )
    return observations, counts


def encode_run(obs, encoder, cfg, dimension):
    return aggregate(obs, encoder, cfg["selection"]["batch"], dimension)
