"""Measure reviewed archive searches against a running V2 worker."""

import argparse
import json
import math
import threading
import time
import uuid
from statistics import median

import psutil
import requests


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=uuid.UUID)
    parser.add_argument("prompt")
    parser.add_argument("--api", default="http://localhost:8003")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--allow-indexing", action="store_true")
    parser.add_argument(
        "--cold",
        action="store_true",
        help="Require all jobs to be new on the first run and cached thereafter",
    )
    parser.add_argument(
        "--camera",
        action="append",
        type=uuid.UUID,
        help="Restrict the reviewed scope to this camera UUID (repeatable)",
    )
    parser.add_argument("--worker-pid", type=int)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Choose at least one run")
    base = f"{args.api}/v2/sites/{args.site}"
    session = requests.Session()
    samples = []
    initial_scope = None
    worker = psutil.Process(args.worker_pid) if args.worker_pid else None
    memory = []

    def sample():
        while True:
            memory.append(worker.memory_info().rss)
            time.sleep(0.2)

    if worker:
        worker.cpu_percent()
        threading.Thread(target=sample, daemon=True).start()
    for index in range(args.runs):
        start = time.perf_counter()
        response = session.post(
            base + "/search-plans", json={"prompt": args.prompt}, timeout=60
        )
        response.raise_for_status()
        review = response.json()
        plan = review.get("processing")
        if not plan:
            raise SystemExit(review["interpretation"])
        if args.camera:
            parsed = review["interpretation"]
            ids = [str(camera) for camera in args.camera]
            if not set(ids) <= set(parsed["camera_scope"]["included_camera_ids"]):
                raise SystemExit("Selected camera lies outside the prompt scope")
            interval = parsed["time_range"]
            response = session.post(
                f"{base}/search-plans/{plan['plan_id']}/scope",
                json=dict(
                    camera_ids=ids,
                    starts_at=interval["starts_at"],
                    ends_at=interval["ends_at"],
                ),
                timeout=60,
            )
            response.raise_for_status()
            plan = response.json()["processing"]
        scope = (
            review["interpretation"]["time_range"]["starts_at"],
            review["interpretation"]["time_range"]["ends_at"],
            sorted(
                (row["camera_id"], row["covered_seconds"]) for row in plan["coverage"]
            ),
            plan["segment_count"],
        )
        if initial_scope is None:
            initial_scope = scope
        elif scope != initial_scope:
            raise SystemExit(
                "Scope changed during benchmark. Use fixed dates and times."
            )
        counts = plan["work_counts"]
        if not sum(counts.values()):
            raise SystemExit("No feature jobs in plan")
        if args.cold and not index and (counts["cached"] or counts["shared"]):
            raise SystemExit(f"Expected only fresh work. Plan has {counts}")
        covered = sum(row["covered_seconds"] for row in plan["coverage"])
        if not covered:
            raise SystemExit("No footage in the selected interval")
        if counts["shared"] or counts["to_queue"]:
            if index or not (args.allow_indexing or args.cold):
                raise SystemExit(f"Expected cached work only. Plan has {counts}")
        planned = time.perf_counter()
        response = session.post(
            f"{base}/search-plans/{plan['plan_id']}/submit",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            timeout=60,
        )
        response.raise_for_status()
        request = response.json()["id"]
        submitted = time.perf_counter()
        print(json.dumps(dict(request=request, work=counts)), flush=True)
        while True:
            response = session.get(
                f"{base}/search-requests/{request}/results", timeout=180
            )
            response.raise_for_status()
            result = response.json()
            if result["status"] != "processing":
                break
            if time.perf_counter() - start > 1800:
                raise TimeoutError(request)
            time.sleep(0.5)
        elapsed = time.perf_counter() - start
        progress = result.get("progress") or {}
        if progress.get("complete") != sum(counts.values()) or any(
            progress.get(k) for k in ("failed", "blocked", "queued", "leased")
        ):
            raise RuntimeError(f"Incomplete benchmark request {request}: {progress}")
        print(
            json.dumps(
                dict(
                    work=counts,
                    covered_seconds=covered,
                    missing_seconds=sum(
                        row["missing_seconds"] for row in plan["coverage"]
                    ),
                    segments=plan["segment_count"],
                    plan_s=round(planned - start, 3),
                    submit_s=round(submitted - planned, 3),
                    results_s=round(start + elapsed - submitted, 3),
                    total_s=round(elapsed, 3),
                    status=result["status"],
                    matches=len(result["results"]),
                )
            ),
            flush=True,
        )
        if not (counts["shared"] or counts["to_queue"]):
            samples.append(elapsed)
    if worker:
        print(
            json.dumps(
                dict(
                    worker_peak_mib=round(max(memory) / 2**20, 1),
                    worker_cpu_percent=worker.cpu_percent(),
                )
            )
        )
    if samples:
        print(
            json.dumps(
                dict(
                    warm_runs=len(samples),
                    median_s=round(median(samples), 3),
                    p95_s=round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 3),
                    logical_cpus=psutil.cpu_count(),
                    ram_gib=round(psutil.virtual_memory().total / 2**30, 2),
                )
            )
        )


if __name__ == "__main__":
    main()
