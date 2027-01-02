"""Local CPU/GPU worker for V2 tracking, text features and text-query vectors."""

from __future__ import annotations

import base64
import json
import logging
import math
import os
import socket
import time
from collections import OrderedDict
from datetime import datetime
from pathlib import Path, PurePosixPath
from threading import Event, Lock, Thread
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
from weakref import WeakKeyDictionary

import cv2
import yaml
from app.core.archive_media import media_path
from app.core.contracts import Frame
from app.detection.yolo import PersonDetector
from app.processing.selection import select
from app.reid.semantic import MODEL
from app.search.clothing_color import COLOR_KEY, crop_colors
from app.tracking.bytetrack import Tracker
from dotenv import load_dotenv

SAMPLING_FPS = 2
LOG = logging.getLogger("scout.archive_worker")
DETECTORS = {}
ENCODER = None
REID_ENCODER = None
TEXT_VECTORS = WeakKeyDictionary()
TEXT_CACHE_LOCK = Lock()
TEXT_CACHE_LIMIT = 256
# Share frozen, eval-only encoders. Serialize cold loads to bound peak RAM,
# but never make the interactive poller wait for a whole recording segment.
MODEL_LOAD = Lock()


class Api:
    def __init__(self, url):
        self.url = url.rstrip("/")
        self.opener = build_opener(ProxyHandler({}))

    def request(self, method, path, body=None, timeout=60):
        data = None if body is None else json.dumps(body, allow_nan=False).encode()
        headers = {} if body is None else {"Content-Type": "application/json"}
        if data is None and method == "POST":
            data = b""
        request = Request(
            self.url + path,
            data=data,
            headers=headers,
            method=method,
        )
        if key := os.getenv("PERSONREID_WORKER_KEY"):
            request.add_header("Authorization", "Bearer " + key)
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
    host_root = Path(os.environ.get("ARCHIVE_HOST_ROOT", "archive")).resolve()
    root = PurePosixPath(container_root)
    if root.is_relative_to("/archive"):
        relative_root = root.relative_to("/archive")
        source_root = (host_root / Path(*relative_root.parts)).resolve()
    elif (
        os.name == "nt"
        and os.environ.get("ARCHIVE_HOST_ROOT")
        and Path(container_root).is_relative_to(host_root)
    ):
        # A native Windows API can lease absolute paths on the worker's host.
        source_root = Path(container_root).resolve()
    else:
        raise ValueError("Source root is outside the configured archive mount")
    if not source_root.is_relative_to(host_root):
        raise ValueError("Source root is outside the configured archive mount")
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

    site = work["site_id"]
    attempt_prefix = (
        f"v2_media/{site}/{work['segment_id']}/{work['work_id']}-a{work['attempt']}"
    )
    output_root = media_path(f"{attempt_prefix}/crop.jpg", site).parent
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
            locator = f"{attempt_prefix}/{track.key}-{source_index}.jpg"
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
        sizes = _write_crops(path, crops_by_frame, capture_factory, site)
        for observation in observation_rows:
            locator = observation["crop_locator"]
            if locator:
                observation["crop_bytes"] = sizes[locator]
                try:
                    colors = crop_colors(media_path(locator, site))
                except (OSError, ValueError):
                    # A failed optional hint must not block tracking publication.
                    continue
                observation["evidence"][COLOR_KEY] = list(colors)
    return track_rows, observation_rows


def _write_crops(path, crops_by_frame, capture_factory, site):
    # Decode each selected frame once, even when several tracks share it.
    cap = capture_factory(str(path))
    sizes = {}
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
                destination = media_path(locator, site)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(
                    str(destination),
                    crop,
                    [cv2.IMWRITE_JPEG_QUALITY, 88],
                ):
                    raise OSError("Could not write selected person crop")
                sizes[locator] = destination.stat().st_size
    finally:
        cap.release()
    return sizes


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
    with MODEL_LOAD:
        if ENCODER is None:
            from app.reid.semantic_encoder import SemanticEncoder

            ENCODER = SemanticEncoder(device=processing_device())
        return ENCODER


def load_reid_encoder(model_id):
    global REID_ENCODER
    from app.reid.registry import build, verified_model

    with MODEL_LOAD:
        cfg = verified_model(model_id)
        if REID_ENCODER is None or REID_ENCODER[0] != model_id:
            REID_ENCODER = None
            encoder = build(cfg, device=processing_device())
            REID_ENCODER = (model_id, encoder)
        return REID_ENCODER[1]


def _appearance_items(tracks, encoder, batch_size):
    """Batch across tracks, retaining the existing per-track pooling contract."""
    from app.reid.search import descriptor

    if not 0 <= batch_size <= 128:
        raise ValueError("ARCHIVE_APPEARANCE_BATCH must be between 0 and 128")
    if not batch_size:
        return [
            (key, descriptor(encoder.encode(paths, batch_size=16)).tolist())
            for key, paths in tracks.items()
        ]
    pairs = [(key, path) for key, paths in tracks.items() for path in paths]
    grouped = {key: [] for key in tracks}
    for start in range(0, len(pairs), batch_size):
        batch = pairs[start : start + batch_size]
        vectors = encoder.encode([path for _, path in batch], batch_size=batch_size)
        for (key, _), vector in zip(batch, vectors, strict=True):
            grouped[key].append(vector)
    return [(key, descriptor(vectors).tolist()) for key, vectors in grouped.items()]


def process_appearance(api, work):
    query = urlencode({"worker_id": work["lease_owner"], "attempt": work["attempt"]})
    path = "/v2/processing/" + str(work["work_id"]) + "/appearance-inputs?" + query
    response = api.request("GET", path)
    from app.reid.registry import (
        appearance_preprocessing,
        archive_identity,
        fingerprint,
        resolve,
    )

    cfg = resolve(response["model"])
    identity = fingerprint(cfg), appearance_preprocessing("training" in cfg)
    if (response["model"], response.get("preprocessing", identity[1])) != identity or (
        "fingerprint" in work and archive_identity(work["fingerprint"]) != identity
    ):
        raise ValueError("Appearance model fingerprint changed during processing")
    tracks = {}
    for item in response["items"]:
        crop = media_path(item["locator"], work["site_id"])
        if not crop.is_file():
            raise ValueError("Selected crop disappeared before appearance encoding")
        tracks.setdefault(item["track_id"], []).append(crop)
    encoder = load_reid_encoder(response["model"])
    items = _appearance_items(
        tracks, encoder, int(os.getenv("ARCHIVE_APPEARANCE_BATCH", "0"))
    )
    api.request(
        "POST",
        "/v2/processing/" + str(work["work_id"]) + "/appearance",
        {
            "worker_id": work["lease_owner"],
            "attempt": work["attempt"],
            "items": items,
            "model_id": identity[0],
            "preprocessing": identity[1],
        },
        timeout=180,
    )


def process_semantic(api, work):
    encoder = load_encoder()
    response = semantic_inputs(api, work)
    if response["model"] != MODEL:
        raise ValueError("Semantic model fingerprint changed during processing")
    items = []
    for item in response["items"]:
        path = media_path(item["locator"], work["site_id"])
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


def appearance_query(job):
    from io import BytesIO

    from app.reid.registry import appearance_preprocessing, fingerprint, resolve
    from app.reid.search import descriptor

    model = job["model_id"]
    cfg = resolve(model)
    if fingerprint(cfg) != model:
        raise ValueError("Incompatible appearance model")
    preprocessing = appearance_preprocessing("training" in cfg)
    crop = BytesIO(base64.b64decode(job["image"], validate=True))
    vector = descriptor(load_reid_encoder(model).encode([crop]))
    return {
        "model_id": model,
        "preprocessing": preprocessing,
        "vector": vector.tolist(),
    }


def text_query(api, *, appearance_only=False, warming=False):
    path = "/v1/semantic-worker/poll?photos=true&appearance=true"
    if warming:
        path = "/v1/semantic-worker/poll?photos=true&text_jobs=false&warming=true"
    elif appearance_only:
        path += "&text_jobs=false"
    job = api.request("POST", path)
    if not job:
        return False
    if job["action"] == "archive-appearance":
        try:
            result = appearance_query(job)
        except Exception:
            LOG.exception("Archive appearance query failed")
            result = {
                "error": "Appearance encoding failed. Check the local model and worker."
            }
        api.request("POST", f"/v1/image-worker/{job['token']}", result)
        return True
    if job["action"] == "detect":
        try:
            from scripts.processing.image_query import predict

            result = {"model_id": job["model_id"], **predict(job)}
        except Exception:
            LOG.exception("Archive photo detection failed")
            result = {"error": "Detection unavailable. Crop the person manually."}
        api.request("POST", f"/v1/image-worker/{job['token']}", result)
        return True
    try:
        encoder = load_encoder()
        description = base64.b64decode(job["image"], validate=True).decode("utf-8")
        comparisons = job.get("comparisons", [])
        if not isinstance(comparisons, list) or len(comparisons) > 5:
            raise ValueError("Invalid text comparison batch")
        prompts = list(dict.fromkeys([description, *comparisons]))
        with TEXT_CACHE_LOCK:
            cache = TEXT_VECTORS.setdefault(encoder, OrderedDict())
            missing = [prompt for prompt in prompts if prompt not in cache]
        if missing:
            encoded = dict(zip(missing, encoder.text(missing), strict=True))
            with TEXT_CACHE_LOCK:
                cache = TEXT_VECTORS.setdefault(encoder, OrderedDict())
                for prompt, vec in encoded.items():
                    cache[prompt] = vec
                    if len(cache) > TEXT_CACHE_LIMIT:
                        cache.popitem(last=False)
                vectors = {prompt: cache[prompt] for prompt in prompts}
        else:
            with TEXT_CACHE_LOCK:
                for prompt in prompts:
                    cache.move_to_end(prompt)
                vectors = {prompt: cache[prompt] for prompt in prompts}
        result = {"model_id": MODEL, "vector": vectors[description].tolist()}
        if comparisons:
            result["comparisons"] = {p: vectors[p].tolist() for p in comparisons}
    except Exception:
        LOG.exception("Text query encoding failed")
        result = {"error": "Check CLIP worker or shorten the description."}
    api.request("POST", f"/v1/image-worker/{job['token']}", result)
    return True


def v1_semantic_batch(api):
    batch = api.request("POST", "/v1/semantic-worker/batch")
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


def answer_archive_probe(api):
    endpoint = "/v2/processing/archive-setup/probe"
    try:
        probe = api.request("GET", endpoint).get("probe")
    except RuntimeError as error:
        if isinstance(error.__cause__, HTTPError) and error.__cause__.code == 404:
            return
        raise
    if not probe:
        return
    try:
        _, path = archive_path(probe["root"], probe["path"])
        stat = path.stat()
        with path.open("rb") as stream:
            readable = bool(stream.read(1)) and (
                stat.st_size == probe["bytes"]
                and str(stat.st_mtime_ns) == probe["modified_ns"]
            )
    except (OSError, ValueError):
        readable = False
    api.request(
        "POST",
        endpoint,
        {
            "source": probe["source"],
            "token": probe["token"],
            "readable": readable,
        },
    )


def warm_text(ready):
    started = time.monotonic()
    try:
        load_encoder().text(["person"])
        LOG.info("Text search ready after %.1f seconds", time.monotonic() - started)
    except Exception:
        LOG.exception("Text warmup failed. Retrying on the next text request.")
    finally:
        ready.set()


def serve_queries(api, stopped, *, appearance_only=False):
    """One interactive consumer with its own HTTP client and bounded retry."""
    ready = Event()
    if not appearance_only and os.getenv("ARCHIVE_WARM_TEXT") == "1":
        Thread(target=warm_text, args=(ready,), daemon=True, name="warm-text").start()
    else:
        ready.set()
    while not stopped.is_set():
        try:
            if not ready.is_set():
                text_query(api, warming=True)
                stopped.wait(1)
            elif not text_query(api, appearance_only=appearance_only):
                stopped.wait(0.2)
        except Exception:
            LOG.exception("Interactive query poll failed")
            stopped.wait(1)


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    load_dotenv()
    role = os.getenv("ARCHIVE_ROLE", "all").strip().lower()
    if role not in {"all", "text", "ingest", "appearance"}:
        raise ValueError("ARCHIVE_ROLE must be all, text, appearance or ingest")
    batch_size = int(os.getenv("ARCHIVE_APPEARANCE_BATCH", "0"))
    if not 0 <= batch_size <= 128:
        raise ValueError("ARCHIVE_APPEARANCE_BATCH must be between 0 and 128")
    LOG.info("Archive worker role=%s device=%s", role, processing_device())
    api = Api(os.getenv("API_BASE_URL", "http://127.0.0.1:8000") + "/")
    LOG.info("Polling archive API at %s", api.url)
    if role in {"text", "appearance"}:
        return serve_queries(api, Event(), appearance_only=role == "appearance")
    if role == "ingest":
        return serve_indexing(api)
    stopped = Event()
    queries = Thread(
        name="interactive-search",
        target=serve_queries,
        args=(Api(api.url), stopped),
        daemon=True,
    )
    queries.start()
    try:
        serve_indexing(api)
    finally:
        stopped.set()
        queries.join(timeout=5)


def serve_indexing(api):
    worker_id = f"archive-{socket.gethostname()}-{os.getpid()}"
    probe_after = 0
    while True:
        try:
            if time.monotonic() >= probe_after:
                probe_after = time.monotonic() + 5
                answer_archive_probe(api)
            if v1_semantic_batch(api):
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
