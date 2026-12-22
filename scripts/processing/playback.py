"""Build local seekable H.264 previews without altering prediction artifacts."""

import argparse
import hashlib
import json
import logging
from fractions import Fraction
from pathlib import Path
from statistics import median
from uuid import uuid4

import av
import cv2
from app.api.client import Client
from app.core.config import load_settings
from app.pipeline.ingestion import ScoutReader, VideoReader
from app.pipeline.verify import lines

ROOT = Path("artifacts/playback")
TIME_BASE = Fraction(1, 1000000)


def encode(path, frames, clock, nominal):
    """Retain source frame numbers and timestamps, including discontinuities."""
    timeline = []
    periods = [
        b - a
        for a, b in zip(clock, clock[1:], strict=False)
        if a is not None and b is not None and b > a
    ]
    period = max(1, round(median(periods) if periods else nominal))
    stream = None
    with av.open(
        str(path), "w", format="mp4", options={"movflags": "+faststart"}
    ) as output:
        for frame, stamp in zip(frames, clock, strict=True):
            if (
                stamp is None
                or frame.image is None
                or (timeline and stamp <= timeline[-1][1])
            ):
                continue
            if stream is None:
                h, w = frame.image.shape[:2]
                scale = min(1, 960 / w, 540 / h)
                width, height = max(2, int(w * scale / 2) * 2), max(
                    2, int(h * scale / 2) * 2
                )
                stream = output.add_stream(
                    "libx264", rate=Fraction(1000000, period).limit_denominator(1000)
                )
                stream.width, stream.height = width, height
                stream.pix_fmt = "yuv420p"
                stream.codec_context.time_base = TIME_BASE
                stream.time_base = TIME_BASE
                stream.options = {
                    "preset": "veryfast",
                    "crf": "20",
                    "bf": "0",
                    "g": "24",
                    "threads": "2",
                }
            timeline.append([frame.index, stamp])
            image = cv2.resize(
                frame.image, (width, height), interpolation=cv2.INTER_AREA
            )
            item = av.VideoFrame.from_ndarray(image, format="bgr24")
            item.time_base = TIME_BASE
            item.pts = stamp - timeline[0][1]
            output.mux(stream.encode(item))
        if stream is None:
            raise ValueError("No timed frames")
        output.mux(stream.encode())
    return dict(width=width, height=height, period=period, timeline=timeline)


def prepare(job, settings):
    req = job.payload
    if req.parent_id:
        raise ValueError("Prepare the original run instead")
    tracking = (
        Path("artifacts/runs/phase51_full")
        if req.mode == "saved"
        else Path("artifacts/jobs")
        / job.id
        / str(job.checkpoint["tracking"])
        / "tracking"
        / job.id
    )
    clocks = {s.camera: [] for s in req.sources}
    for row in lines(tracking / "detections.jsonl"):
        camera = row["camera"]
        if row["frame"] != req.start + len(clocks[camera]):
            raise ValueError("Unexpected detection order")
        clocks[camera].append(row["timestamp_us"])
    folder = ROOT / job.id / str(job.checkpoint["tracking"])
    folder.mkdir(parents=True, exist_ok=True)
    for source in req.sources:
        cam = source.camera
        temp = folder / (uuid4().hex + ".part")
        try:
            clock = clocks[cam]
            if len(clock) != (source.frames or req.end - req.start):
                raise ValueError("Incomplete frame clock")
            nominal = 100000
            if req.mode == "video":
                base = (settings.data_root / "videos").resolve()
                path = (base / source.file).resolve()
                if path.parent != base:
                    raise ValueError("Invalid source")
                if source.sha256:
                    with path.open("rb") as f:
                        if (
                            hashlib.file_digest(f, "sha256").hexdigest()
                            != source.sha256
                        ):
                            raise ValueError("Source changed")
                reader = VideoReader({cam: path}, {cam: source.offset_us})
                with av.open(str(path)) as video:
                    fps = video.streams.video[0].average_rate
                    if fps:
                        nominal = 1000000 / float(fps)
            else:
                if not settings.scout_root:
                    raise ValueError("Set SCOUT_ROOT to the approved local dataset")
                reader = ScoutReader(settings.scout_root, 1)
            data = encode(
                temp,
                reader.frames(cam, req.start, req.start + len(clock)),
                clock,
                nominal,
            )
            temp.replace(folder / f"{cam}.mp4")
            temp.write_text(json.dumps(data, separators=(",", ":")))
            temp.replace(folder / f"{cam}.json")
        except Exception:
            logging.exception("Preview unavailable for camera %d", cam)
        finally:
            temp.unlink(missing_ok=True)


def backfill_uploads(client, settings):
    """Prepare missing previews for uploads ingested before continuous playback."""
    offset = 0
    while True:
        jobs = client.jobs(offset)
        for job in jobs:
            if (
                job.status != "completed"
                or job.payload.parent_id
                or not job.payload.sources[0].sha256
            ):
                continue
            folder = ROOT / job.id / str(job.checkpoint["tracking"])
            if any(
                not (folder / f"{s.camera}.{suffix}").is_file()
                for s in job.payload.sources
                for suffix in ("json", "mp4")
            ):
                print("Preparing previews for", job.id)
                prepare(job, settings)
        if len(jobs) < 20:
            return
        offset += len(jobs)


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run")
    source.add_argument("--backfill-uploads", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    with Client(settings.api_base_url) as client:
        if args.backfill_uploads:
            logging.basicConfig(level=logging.INFO)
            logging.getLogger("httpx").setLevel(logging.WARNING)
            return backfill_uploads(client, settings)
        job = client.status(args.run)
    if job.status not in ("running", "completed") or "tracking" not in job.checkpoint:
        parser.error("Tracking must be complete")
    prepare(job, settings)


if __name__ == "__main__":
    main()
