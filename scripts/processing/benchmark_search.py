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
    parser.add_argument("--worker-pid", type=int)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Choose at least one run")
    base = f"{args.api}/v2/sites/{args.site}"
    session = requests.Session()
    samples = []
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
        counts = plan["work_counts"]
        covered = sum(row["covered_seconds"] for row in plan["coverage"])
        if not covered:
            raise SystemExit("No footage in the selected interval")
        if counts["shared"] or counts["to_queue"]:
            if index or not args.allow_indexing:
                raise SystemExit(f"Expected cached work only. Plan has {counts}")
        planned = time.perf_counter()
        response = session.post(
            f"{base}/search-plans/{plan['plan_id']}/submit",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            timeout=60,
        )
        response.raise_for_status()
        request = response.json()["id"]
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
        if any((result.get("progress") or {}).get(k) for k in ("failed", "blocked")):
            raise RuntimeError(request)
        print(
            json.dumps(
                dict(
                    work=counts,
                    covered_seconds=covered,
                    plan_s=round(planned - start, 3),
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
