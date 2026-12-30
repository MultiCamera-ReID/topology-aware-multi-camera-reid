"""Register or resume a local API job. Only the API writes to PostgreSQL."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from app.api.client import Client
from app.api.contracts import Registration
from app.core.config import load_settings


def interpreter(env):
    return str(Path(env) / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))


def graph_file(request, data, track, run):
    target = data / "topology/graph.json"
    target.parent.mkdir(parents=True)
    if request.mode == "scout":
        shutil.copyfile("artifacts/scout/topology/graph.json", target)
    else:
        run(
            sys.executable,
            "scripts.processing.camera_graph",
            "--run",
            track,
            "--output",
            target,
            *(["--graph-id", request.graph_id] if request.graph_id else []),
        )
    return target


def execute(client, rid, settings, *, queued=False):
    token = uuid4()

    def notify(action="progress", **kwargs):
        return client.update(rid, action, token, **kwargs)

    job = notify("claim", queued=True) if queued else notify("claim")
    if job.status == "completed":
        return job
    request = job.payload
    root = Path("artifacts/jobs") / job.id
    attempt = root / str(job.attempt)

    def stage(name):
        return root / str(job.checkpoint.get(name, job.attempt)) / name

    def run(exe, module, *args):
        with (attempt / "worker.log").open("a") as log:
            with subprocess.Popen(
                [exe, "-m", module, *map(str, args)],
                stdout=log,
                stderr=subprocess.STDOUT,
                env=dict(
                    os.environ,
                    OMP_NUM_THREADS="4",
                    OPENBLAS_NUM_THREADS="1",
                    YOLO_AUTOINSTALL="false",
                ),
            ) as child:
                try:
                    while child.poll() is None:
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            notify()
                except BaseException:
                    child.terminate()
                    raise
                if child.returncode:
                    raise RuntimeError(f"{module} failed. See {attempt}/worker.log")

    current = "setup"
    try:
        attempt.mkdir(parents=True, exist_ok=False)
        (attempt / "request.json").write_text(request.model_dump_json())
        track = stage("tracking") / job.id
        assoc = stage("association")
        evaluation = stage("evaluation")
        if request.parent_id:
            from types import SimpleNamespace

            from app.storage.ingest import paths

            parent = client.status(request.parent_id)
            source, _, _, original_graph = paths(
                SimpleNamespace(
                    id=parent.id,
                    checkpoint=parent.checkpoint,
                    payload=parent.payload.model_dump(),
                )
            )
        for current in ("tracking", "association", "evaluation"):
            if current in job.checkpoint:
                continue
            print(job.id, current, flush=True)
            if request.mode == "saved":
                # Read-only import of the audited full SCOUT validation baseline.
                marker = {
                    "tracking": "runs/phase51_full/verification.json",
                    "association": "phase6/verification.json",
                    "evaluation": "phase6/automatic/report.json",
                }[current]
                if not (Path("artifacts") / marker).is_file():
                    raise FileNotFoundError(marker)
            elif current == "tracking" and request.parent_id:
                run(
                    interpreter(".venv-worker"),
                    "scripts.processing.reencode",
                    source,
                    track,
                    parent.id,
                    request.encoder_id,
                )
                run(sys.executable, "scripts.processing.verify_run", track)
            elif current == "tracking":
                if request.mode == "video":
                    base = (settings.data_root / "videos").resolve()
                    videos = {}
                    for source in request.sources:
                        path = (base / source.file).resolve()
                        if path.parent != base or not path.is_file():
                            raise ValueError("Missing registered video")
                        info = dict(path=str(path), offset_us=source.offset_us)
                        if source.sha256:
                            with path.open("rb") as video:
                                digest = hashlib.file_digest(
                                    video, "sha256"
                                ).hexdigest()
                            if digest != source.sha256:
                                raise ValueError("Recording checksum changed")
                            info.update(frames=source.frames, sha256=digest)
                            notify()
                        else:
                            with path.open("rb") as video:
                                info["content_sha256"] = hashlib.file_digest(
                                    video, "sha256"
                                ).hexdigest()
                            notify()
                        videos[source.camera] = info
                    manifest = attempt / "videos.json"
                    manifest.write_text(json.dumps(videos))
                    args = ["--dataset", "video", "--video-manifest", manifest]
                else:
                    if not settings.scout_root:
                        raise ValueError("Set SCOUT_ROOT")
                    args = ["--root", settings.scout_root]
                run(
                    interpreter(".venv-worker"),
                    "scripts.processing.run_pipeline",
                    *args,
                    *(["--model-id", request.encoder_id] if request.encoder_id else []),
                    "--config",
                    "configs/pipeline_scout_tracking.yaml",
                    "--output",
                    track.parent,
                    "--run-id",
                    job.id,
                    "--start-frame",
                    request.start,
                    "--end-frame",
                    request.end,
                    "--cameras",
                    *[s.camera for s in request.sources],
                )
                run(sys.executable, "scripts.processing.verify_run", track)
            elif current == "association":
                data = attempt / "data"
                if request.parent_id:
                    graph = data / "topology/graph.json"
                    graph.parent.mkdir(parents=True)
                    shutil.copyfile(original_graph, graph)
                else:
                    graph = graph_file(request, data, track, run)
                run(
                    sys.executable,
                    "scripts.processing.associate",
                    "--run",
                    track,
                    "--data",
                    data,
                    "--output",
                    assoc,
                    "--replay",
                )
                shutil.copyfile(graph, assoc / "graph.json")
                run(
                    sys.executable,
                    "scripts.processing.verify_association",
                    assoc,
                    "--data",
                    data,
                )
            elif request.mode == "scout":
                if not settings.scout_root:
                    raise ValueError("Set SCOUT_ROOT")
                run(
                    interpreter(".venv-evaluation"),
                    "scripts.evaluation.evaluate_tracking",
                    "--run-id",
                    job.id,
                    "--output",
                    track.parent,
                    "--root",
                    settings.scout_root,
                )
                run(
                    sys.executable,
                    "scripts.evaluation.evaluate_identity",
                    "--mode",
                    "automatic",
                    "--root",
                    settings.scout_root,
                    "--association",
                    assoc,
                    "--output",
                    evaluation,
                )
            else:
                evaluation.mkdir()
            job = notify(stage=current)
        if not request.parent_id and (request.mode == "video" or settings.scout_root):
            current = "playback"
            run(sys.executable, "scripts.processing.playback", "--run", job.id)
        current = "ingestion"
        return notify("ingest")
    except BaseException:
        from contextlib import suppress

        with suppress(Exception):
            notify(
                error=f"{current} interrupted or failed. Inspect attempt {job.attempt}."
            )
        raise


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--request", type=Path)
    source.add_argument("--resume")
    source.add_argument("--reencode")
    parser.add_argument("--model-id")
    parser.add_argument("--key")
    args = parser.parse_args()
    settings = load_settings()
    client = Client(settings.api_base_url)
    try:
        rid = args.resume
        if bool(args.model_id) != bool(args.reencode):
            parser.error("Use --reencode with --model-id")
        if args.reencode:
            if not args.key:
                parser.error("--key required for registration")
            parent = client.status(args.reencode)
            payload = parent.payload.model_dump()
            payload.update(
                parent_id=parent.id,
                encoder_id=args.model_id,
                mode="video" if parent.payload.mode == "video" else "scout",
            )
            rid = client.register(Registration(**payload), args.key).id
        if args.request:
            if not args.key:
                parser.error("--key required for registration")
            request = Registration.model_validate_json(args.request.read_bytes())
            rid = client.register(request, args.key).id
        print(execute(client, rid, settings).model_dump_json())
    finally:
        client.close()


if __name__ == "__main__":
    main()
