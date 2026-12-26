"""Local CPU/GPU worker for V2 tracking, text features and text-query vectors."""

from __future__ import annotations

import base64
import json
import logging
import math
import os
import socket
import time
from datetime import datetime
from pathlib import Path, PurePosixPath
from threading import Event, Thread
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

import cv2
import yaml
from app.core.contracts import Frame
from app.detection.yolo import PersonDetector
from app.processing.selection import select
from app.reid.semantic import MODEL
from app.tracking.bytetrack import Tracker
from dotenv import load_dotenv

SAMPLING_FPS = 2
LOG = logging.getLogger("scout.archive_worker")
DETECTORS = {}
ENCODER = None
REID_ENCODER = None


class Api:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method, path, body=None, timeout=60):
        data = None if body is None else json.dumps(body, allow_nan=False).encode()
        request = Request(
            self.url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:1000]
            raise RuntimeError(f"API {error.code}: {detail}") from error
        except (OSError, URLError) as error:
            raise RuntimeError(f"Archive API unavailable: {error}") from error


def archive_path(container_root, external_key):
    allowed = PurePosixPath("/archive")
    root = PurePosixPath(container_root)
    try:
        relative_root = root.relative_to(allowed)
    except ValueError as error:
        raise ValueError(
            "Source root is outside the configured archive mount"
        ) from error
    host_root = Path(os.environ.get("ARCHIVE_HOST_ROOT", "archive")).resolve()
    source_root = (host_root / Path(*relative_root.parts)).resolve()
    relative = PurePosixPath(external_key)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Recording path escapes the configured archive root")
    path = (source_root / Path(*relative.parts)).resolve()
    path.relative_to(source_root)
    return source_root, path


def process_tracking(work, *, capture_factory=None):
    source_root, path = archive_path(
        work["source_settings"]["root"], work["external_key"]
    )
    signature = path.stat()
    if (
        signature.st_size != work["file_bytes"]
        or signature.st_mtime_ns != work["modified_ns"]
    ):
        raise ValueError("Source file changed after the API lease")
    with Path("configs/pipeline.yaml").open(encoding="utf-8") as stream:
        cfg = yaml.safe_load(stream)
    fps = 0.0
    capture_factory = capture_factory or cv2.VideoCapture
    cap = capture_factory(str(path))
    if not cap.isOpened():
        raise ValueError("Cannot open the registered source video")
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not math.isfinite(fps) or fps <= 0 or frame_count <= 0:
            raise ValueError("Video frame rate or duration is unavailable")
        segment_start = _datetime(work["starts_at"])
        segment_end = _datetime(work["ends_at"])
        recording_start = _datetime(work["recording_starts_at"])
        recording_offset = (segment_start - recording_start).total_seconds()
        segment_seconds = (segment_end - segment_start).total_seconds()
        first = max(0, int(math.floor(recording_offset * fps)))
        last = min(
            frame_count, int(math.ceil((recording_offset + segment_seconds) * fps))
        )
        stride = max(1, round(fps / SAMPLING_FPS))
        cap.set(cv2.CAP_PROP_POS_FRAMES, first)
        numeric_camera = 0
        tracker = Tracker(numeric_camera, str(work["work_id"]), cfg["tracker"])
        device = processing_device()
        detector_path = Path("models") / cfg["detector"]["weights"]
        cache_key = (str(detector_path.resolve()), device)
        detector = DETECTORS.get(cache_key)
        if detector is None:
            detector = PersonDetector(detector_path, cfg["detector"], device)
            DETECTORS[cache_key] = detector
        sampled_to_source = {}
        frames = []
        source_frame = first
        sampled_index = 0

        def consume(batch):
            if not batch:
                return
            detections = detector(batch)
            for frame, boxes in zip(batch, detections, strict=True):
                tracker.update(frame, boxes)

        while source_frame < last:
            ok, image = cap.read()
            if not ok:
                raise ValueError(f"Video decode stopped before frame {source_frame}")
            if (source_frame - first) % stride == 0:
                pts_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
                if not math.isfinite(pts_ms) or pts_ms < 0:
                    pts_ms = source_frame * 1000 / fps
                offset_us = round(pts_ms * 1000 - recording_offset * 1_000_000)
                offset_us = max(0, offset_us)
                frame = Frame(numeric_camera, sampled_index, offset_us, image)
                sampled_to_source[sampled_index] = source_frame
                frames.append(frame)
                if len(frames) >= cfg["detector"]["batch"]:
                    consume(frames)
                    frames = []
                sampled_index += 1
            source_frame += 1
        consume(frames)
    finally:
        cap.release()

    output_root = (
        Path("artifacts/v2_media")
        / str(work["site_id"])
        / str(work["segment_id"])
        / f"{work['work_id']}-a{work['attempt']}"
    )
    output_root.mkdir(parents=True, exist_ok=True)
    track_rows, observation_rows = [], []
    crops_by_frame = {}
    for track in tracker.tracks.values():
        track_observations = track.observations
        if not track_observations:
            continue
        offsets = [max(0, int(obs.timestamp_us or 0)) for obs in track_observations]
        track_rows.append(
            {
                "local_key": track.key,
                "start_us": min(offsets),
                "end_us": max(offsets),
            }
        )
        chosen = {
            item.frame: item for item in select(track, cfg["selection"], output_root)
        }
        source_to_image = {}
        for sampled_frame, item in chosen.items():
            source_index = sampled_to_source[sampled_frame]
            locator = (
                f"v2_media/{work['site_id']}/{work['segment_id']}/"
                f"{work['work_id']}-a{work['attempt']}/"
                f"{track.key}-{source_index}.jpg"
            )
            crops_by_frame.setdefault(source_index, []).append((item.box, locator))
            source_to_image[sampled_frame] = locator
        for obs in track_observations:
            source_index = sampled_to_source[obs.frame]
            box = [round(value, 2) for value in obs.detection.box]
            selected = chosen.get(obs.frame)
            observation_rows.append(
                {
                    "local_key": track.key,
                    "frame": source_index,
                    "offset_us": max(0, int(obs.timestamp_us or 0)),
                    "evidence": {
                        "box": box,
                        "confidence": round(float(obs.detection.confidence), 5),
                        "width": obs.width,
                        "height": obs.height,
                        "sampled": True,
                        "sample_fps": SAMPLING_FPS,
                        "quality": selected.quality if selected else 0.0,
                    },
                    "crop_locator": source_to_image.get(obs.frame),
                }
            )
    if crops_by_frame:
        _write_crops(path, crops_by_frame, capture_factory)
    return track_rows, observation_rows


def _write_crops(path, crops_by_frame, capture_factory):
    # Decode each selected frame once, even when several tracks share it.
    cap = capture_factory(str(path))
    try:
        if not cap.isOpened():
            raise ValueError("Cannot reopen source video for selected crops")
        first = min(crops_by_frame)
        if first and not cap.set(cv2.CAP_PROP_POS_FRAMES, first):
            raise ValueError("Cannot seek to first selected crop")
        for index in range(first, max(crops_by_frame) + 1):
            if not cap.grab():
                raise ValueError("Selected frame is not decodable")
            if index not in crops_by_frame:
                continue
            ok, image = cap.retrieve()
            if not ok:
                raise ValueError("Selected frame is not decodable")
            for (left, top, right, bottom), locator in crops_by_frame[index]:
                crop = image[top:bottom, left:right]
                if not cv2.imwrite(
                    str(Path("artifacts") / locator),
                    crop,
                    [cv2.IMWRITE_JPEG_QUALITY, 88],
                ):
                    raise OSError("Could not write selected person crop")
    finally:
        cap.release()


def processing_device():
    import torch

    profile = os.getenv("ARCHIVE_DEVICE", "auto").strip().lower()
    if profile not in {"auto", "cpu", "cuda"}:
        raise ValueError("ARCHIVE_DEVICE must be auto, cpu or cuda")
    if profile == "cpu":
        return "cpu"
    if torch.cuda.is_available():
        return "cuda"
    if profile == "cuda":
        raise RuntimeError("ARCHIVE_DEVICE=cuda requires a CUDA-enabled worker")
    return "cpu"


def _datetime(value):
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def semantic_inputs(api, work):
    query = urlencode({"worker_id": work["lease_owner"], "attempt": work["attempt"]})
    return api.request(
        "GET", f"/v2/processing/{work['work_id']}/semantic-inputs?{query}"
    )


def load_encoder():
    global ENCODER
    if ENCODER is None:
        from app.reid.semantic_encoder import SemanticEncoder

        ENCODER = SemanticEncoder(device=processing_device())
    return ENCODER


def load_reid_encoder(model_id):
    global REID_ENCODER
    if REID_ENCODER is None or REID_ENCODER[0] != model_id:
        from app.reid.registry import build, resolve

        REID_ENCODER = None
        encoder = build(resolve(model_id), device=processing_device())
        REID_ENCODER = (model_id, encoder)
    return REID_ENCODER[1]


def process_appearance(api, work):
    query = urlencode({"worker_id": work["lease_owner"], "attempt": work["attempt"]})
    path = "/v2/processing/" + str(work["work_id"]) + "/appearance-inputs?" + query
    response = api.request("GET", path)
    from app.reid.registry import fingerprint, resolve

    if response["model"] != fingerprint(resolve(response["model"])):
        raise ValueError("Appearance model fingerprint changed during processing")
    root = Path("artifacts").resolve()
    media_root = (root / "v2_media").resolve()
    tracks = {}
    for item in response["items"]:
        crop = (root / item["locator"]).resolve()
        crop.relative_to(media_root)
        if not crop.is_file():
            raise ValueError("Selected crop disappeared before appearance encoding")
        tracks.setdefault(item["track_id"], []).append(crop)
    encoder = load_reid_encoder(response["model"])
    from app.reid.search import descriptor

    items = []
    for track_id, paths in tracks.items():
        vectors = encoder.encode(paths, batch_size=16)
        items.append((track_id, descriptor(vectors).tolist()))
    api.request(
        "POST",
        "/v2/processing/" + str(work["work_id"]) + "/appearance",
        {
            "worker_id": work["lease_owner"],
            "attempt": work["attempt"],
            "items": items,
        },
        timeout=180,
    )


def process_semantic(api, work):
    encoder = load_encoder()
    response = semantic_inputs(api, work)
    if response["model"] != MODEL:
        raise ValueError("Semantic model fingerprint changed during processing")
    root = Path("artifacts").resolve()
    media_root = (root / "v2_media").resolve()
    items = []
    for item in response["items"]:
        path = (root / item["locator"]).resolve()
        path.relative_to(media_root)
        if not path.is_file():
            raise ValueError("Selected crop disappeared before semantic encoding")
        items.append((item["media_id"], path))
    results = []
    for start in range(0, len(items), 16):
        batch = items[start : start + 16]
        vectors = encoder.images([path for _, path in batch])
        results.extend(
            [
                (media_id, vector.tolist())
                for (media_id, _), vector in zip(batch, vectors, strict=True)
            ]
        )
    api.request(
        "POST",
        f"/v2/processing/{work['work_id']}/semantic",
        {
            "worker_id": work["lease_owner"],
            "attempt": work["attempt"],
            "items": results,
        },
        timeout=180,
    )


def text_query(api):
    job = api.request("POST", "/v1/semantic-worker/poll", {})
    if not job:
        return False
    try:
        encoder = load_encoder()
        description = base64.b64decode(job["image"], validate=True).decode("utf-8")
        vector = encoder.text([description])[0].tolist()
        result = {"model_id": MODEL, "vector": vector}
    except Exception:
        LOG.exception("Text query encoding failed")
        result = {"error": "Check CLIP worker or shorten the description."}
    api.request("POST", f"/v1/image-worker/{job['token']}", result)
    return True


def v1_semantic_batch(api):
    batch = api.request("POST", "/v1/semantic-worker/batch", {})
    if not batch:
        return False
    try:
        encoder = load_encoder()
        root = Path(batch["root"]).resolve()
        if not root.is_relative_to(Path("artifacts").resolve()) or root.name != "crops":
            raise ValueError("Invalid crop directory")
        pairs = batch["items"]
        paths = [(root / f"{key}-{frame}.png").resolve() for key, frame in pairs]
        if any(path.parent != root for path in paths):
            raise ValueError("Invalid crop path")
        vectors = encoder.images(paths)
        items = [
            [key, frame, vector.tolist()]
            for (key, frame), vector in zip(pairs, vectors, strict=True)
        ]
        result = {"rid": batch["rid"], "model": MODEL, "items": items}
    except Exception:
        LOG.exception("V1 semantic batch failed")
        result = {"rid": batch["rid"], "model": MODEL, "failed": True, "items": []}
    api.request("POST", "/v1/semantic-worker/save", result, timeout=180)
    return True


def heartbeat(api, work, stopped):
    while not stopped.wait(90):
        try:
            api.request(
                "POST",
                f"/v2/processing/{work['work_id']}/renew",
                {"worker_id": work["lease_owner"], "attempt": work["attempt"]},
            )
        except Exception:
            LOG.exception("Lease renewal failed for %s", work["work_id"])
            return


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    load_dotenv()
    LOG.info("Archive processing device: %s", processing_device())
    api = Api(os.getenv("API_BASE_URL", "http://127.0.0.1:8000") + "/")
    worker_id = f"archive-{socket.gethostname()}-{os.getpid()}"
    while True:
        try:
            if text_query(api) or v1_semantic_batch(api):
                continue
            response = api.request(
                "POST",
                "/v2/processing/claim",
                {"worker_id": worker_id, "lease_seconds": 1800},
            )
            work = response.get("work")
            if not work:
                time.sleep(1)
                continue
            stop = Event()
            pulse = Thread(target=heartbeat, args=(api, work, stop), daemon=True)
            pulse.start()
            try:
                if work["stage"] == "tracking":
                    tracks, observations = process_tracking(work)
                    api.request(
                        "POST",
                        f"/v2/processing/{work['work_id']}/tracking",
                        {
                            "worker_id": work["lease_owner"],
                            "attempt": work["attempt"],
                            "tracks": tracks,
                            "observations": observations,
                        },
                        timeout=180,
                    )
                elif work["stage"] == "semantic":
                    process_semantic(api, work)
                elif work["stage"] == "appearance":
                    process_appearance(api, work)
                else:
                    raise ValueError(f"Unsupported archive stage {work['stage']}")
            except Exception as error:
                LOG.exception("Archive work failed: %s", work["work_id"])
                try:
                    api.request(
                        "POST",
                        f"/v2/processing/{work['work_id']}/fail",
                        {
                            "worker_id": work["lease_owner"],
                            "attempt": work["attempt"],
                            "reason": str(error)[:1000],
                        },
                    )
                except Exception:
                    LOG.exception("Could not mark work failed")
            finally:
                stop.set()
        except KeyboardInterrupt:
            return
        except Exception:
            LOG.exception("Archive worker API poll failed")
            time.sleep(5)


if __name__ == "__main__":
    main()
