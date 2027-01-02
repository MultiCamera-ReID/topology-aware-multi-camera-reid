"""Compare ranked sightings on the same SCOUT rehearsal window, never held-out data."""

import argparse
import getpass
import json
import math
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from uuid import UUID, uuid4

WINDOW = {
    "start": "2026-12-30T00:17:30",
    "end": "2026-12-30T00:19:56",
    "timezone": "Asia/Kolkata",
}
CASES = (
    "white shirt",
    "red shirt",
    "blue jacket",
    "yellow shirt",
    "black jacket",
    "green shirt",
    "white shirt",
)


def scope(rows):
    return sorted(
        (
            c["camera_id"],
            c["requested_seconds"],
            c["covered_seconds"],
            sorted((s["starts_at"], s["ends_at"]) for s in c["searchable_intervals"]),
        )
        for c in rows
    )


def review_top(rows, labels):
    """Count explicit judgements only. Short lists are never padded with misses."""
    result = {}
    for field in ("color", "garment"):
        votes = [labels.get(row["media_id"], {}).get(field) for row in rows[:5]]
        known = [vote for vote in votes if isinstance(vote, bool)]
        result[field] = {
            "confirmed": sum(known),
            "rejected": len(known) - sum(known),
            "unreviewed": len(votes) - len(known),
            "precision_at_5": sum(known) / 5 if len(known) == 5 else None,
        }
    return result


def summarize(record, previous=None):
    rows = record["results"]
    coverage = record["coverage"]
    scores = [r["similarity"] for r in rows]
    if scores != sorted(scores, reverse=True):
        raise ValueError("Results are out of relevance order")
    top = [r["media_id"] for r in rows[:5]]
    result = {
        "prompt": record["prompt"],
        "ready": sum(c["covered_seconds"] == c["requested_seconds"] for c in coverage),
        "selected": len(coverage),
        "seconds": record["seconds"],
        "returned": len(rows),
        "repeated_tracks": len(rows) - len({r["track_id"] for r in rows}),
        "top_five": top,
    }
    if previous is not None:
        if previous["prompt"] != record["prompt"] or scope(
            previous["coverage"]
        ) != scope(coverage):
            raise ValueError("Query or searchable intervals changed. Repeat the run.")
        before = [r["media_id"] for r in previous["results"][:5]]
        result["same_order"] = before == top
        result["retained"] = len(set(before) & set(top))
    return result


def full_report(records, cameras):
    """Reject incomplete runs and scope drift, even between different prompts."""
    if cameras < 1 or len(records) != len(CASES):
        raise ValueError("Specify a positive camera count and supply all seven cases")
    expected = scope(records[0]["coverage"])
    interval = ("2026-12-29T18:47:30+00:00", "2026-12-29T18:49:56+00:00")
    for _, _, _, intervals in expected:
        if len(intervals) != 1:
            raise ValueError("Expected one continuous rehearsal interval")
        bounds = [datetime.fromisoformat(value) for value in intervals[0]]
        if (
            any(dt.tzinfo is None for dt in bounds)
            or tuple(dt.astimezone(UTC).isoformat() for dt in bounds) != interval
        ):
            raise ValueError("Expected the designated SCOUT rehearsal interval")
    for garment, row in zip(CASES, records, strict=True):
        if row["prompt"] != f"A person wearing a {garment}":
            raise ValueError("Unexpected rehearsal case or case order")
        coverage = row["coverage"]
        if (
            len(coverage) != cameras
            or len({c["camera_id"] for c in coverage}) != cameras
            or scope(coverage) != expected
            or any(
                c["covered_seconds"] != 146 or c["requested_seconds"] != 146
                for c in coverage
            )
        ):
            raise ValueError("Full rehearsal requires the same 146 seconds per camera")
        if not math.isfinite(row["seconds"]) or row["seconds"] <= 0:
            raise ValueError("Invalid search duration")
    # Check every result list, including the middle queries in an offline report.
    summaries = [summarize(row) for row in records]
    first, last = summaries[0], summaries[-1]
    durations = sorted(row["seconds"] for row in records)
    return {
        "cameras": cameras,
        "queries": len(records),
        "first_seconds": first["seconds"],
        "repeat_seconds": last["seconds"],
        "repeat_same_top_five": first["top_five"] == last["top_five"],
        "repeat_same_order": [r["media_id"] for r in records[0]["results"]]
        == [r["media_id"] for r in records[-1]["results"]],
        "repeated_tracks": sum(row["repeated_tracks"] for row in summaries),
        "median_seconds": median(durations),
        "nearest_rank_p95_seconds": durations[math.ceil(0.95 * len(durations)) - 1],
        "median_stage_seconds": {
            key: median(r["stage_seconds"][key] for r in records)
            for key in ("planning", "submission", "results_including_polling")
        },
    }


def capture(session, base, garment):
    prompt = f"A person wearing a {garment}"
    start = time.monotonic()
    plan = session.post(
        f"{base}/search-plans", json={"prompt": prompt, "window": WINDOW}, timeout=60
    )
    plan.raise_for_status()
    planned = time.monotonic()
    body = plan.json()
    review = body["processing"]
    if not review["can_submit"] or not body["execution_available"]:
        raise RuntimeError("Review the indexed coverage before benchmarking")
    response = session.post(
        f"{base}/search-plans/{review['plan_id']}/submit",
        headers={"Idempotency-Key": uuid4().hex},
        timeout=60,
    )
    response.raise_for_status()
    submitted = time.monotonic()
    request = response.json()["id"]
    while time.monotonic() - start < 180:
        response = session.get(f"{base}/search-requests/{request}/results", timeout=90)
        response.raise_for_status()
        data = response.json()
        if data["status"] == "processing":
            time.sleep(0.5)
            continue
        if data["status"] not in {"completed", "partial_results"}:
            raise RuntimeError(data["status"])
        if data["upper_color"] != garment.split()[0]:
            raise ValueError("The requested colour was not applied")
        finished = time.monotonic()
        return {
            "prompt": prompt,
            "request": request,
            "seconds": round(finished - start, 3),
            "stage_seconds": {
                "planning": round(planned - start, 3),
                "submission": round(submitted - planned, 3),
                "results_including_polling": round(finished - submitted, 3),
            },
            "coverage": data["coverage"],
            "results": [
                {k: row[k] for k in ("media_id", "track_id", "similarity")}
                for row in data["results"]
            ],
        }
    raise TimeoutError(request)


def main():
    import requests

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=UUID)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--offline", action="store_true")
    parser.add_argument(
        "--full-cameras",
        type=int,
        help="Require fixed full coverage and print a run summary",
    )
    parser.add_argument("--port", type=int, default=5239)
    args = parser.parse_args()
    records = []
    if args.offline:
        labels = (
            json.loads(args.labels.read_text(encoding="utf-8")) if args.labels else {}
        )
        for i in range(len(CASES)):
            name = f"{i}.json"
            row = json.loads((args.output / name).read_text(encoding="utf-8"))
            records.append(row)
            prior = (
                json.loads((args.compare / name).read_text(encoding="utf-8"))
                if args.compare
                else None
            )
            summary = summarize(row, prior)
            summary["review"] = review_top(
                row["results"], labels.get(row["prompt"], {})
            )
            print(json.dumps(summary))
        if args.full_cameras is not None:
            print(json.dumps(full_report(records, args.full_cameras)))
        return
    args.output.mkdir(parents=True, exist_ok=False)
    url = f"http://127.0.0.1:{args.port}/v2"
    with requests.Session() as session:
        session.trust_env = False
        login = session.post(
            f"{url}/access/login",
            json={
                "username": input("Operator username: "),
                "password": getpass.getpass(),
            },
            timeout=15,
        )
        login.raise_for_status()
        for i, garment in enumerate(CASES):
            row = capture(session, f"{url}/sites/{args.site}", garment)
            records.append(row)
            name = f"{i}.json"
            (args.output / name).write_text(json.dumps(row), encoding="utf-8")
            prior = (
                json.loads((args.compare / name).read_text(encoding="utf-8"))
                if args.compare
                else None
            )
            print(json.dumps(summarize(row, prior)), flush=True)
        if args.full_cameras is not None:
            print(json.dumps(full_report(records, args.full_cameras)))


if __name__ == "__main__":
    main()
