"""Reconcile standalone search cases from browser outputs in chronological order."""

import argparse
import json
from collections import Counter
from pathlib import Path


def summarize(matrix, runs):
    cases = {row["id"]: row for row in matrix["standalone"]}
    latest = {}
    for run in runs:
        for row in run["standalone"]:
            key = row["id"]
            if key not in cases:
                raise ValueError(f"Unknown case {key}")
            # A missing fixture is not an execution. A failed retest IS one.
            if row["verdict"] != "PENDING_ENV":
                latest[key] = row
    missing = cases.keys() - latest.keys()
    if missing:
        raise ValueError(f"Missing cases: {sorted(missing)}")

    counts = {"original": Counter(), "additional": Counter()}
    categories = {}
    verdicts = Counter()
    requests = 0
    for key, case in cases.items():
        row = latest[key]
        category = categories.setdefault(case["category"], Counter())
        category[row["verdict"]] += 1
        verdicts[row["verdict"]] += 1
        reduced = row.get("reduced_check") or {}
        direct = row.get("sub_res")
        approved = reduced.get("submit")
        if direct and approved:
            raise ValueError(f"Two paths for {key}")
        result = direct or approved
        path = "no_submission"
        if result:
            requests += result["submit_requests_sent"]
            if approved and not reduced.get("reduction_approved"):
                raise ValueError(f"Missing consent for {key}")
            if (
                result["submit_requests_sent"] != 1
                or result["results_status"] != 200
                or result["results_state"] != "completed"
                or not result["payload_valid"]
            ):
                raise ValueError(f"Check submission or retrieval for {key}")
            path = (
                "approved"
                if approved
                else "paused"
                if key == "SEARCH-150"
                else "direct"
            )
        elif row.get("submitted") or row.get("retrieved"):
            raise ValueError(f"Missing submission evidence for {key}")
        counts["original" if case["orig_submitted"] else "additional"][path] += 1
        category[path] += 1
    unique = len(cases) - sum(c["no_submission"] for c in counts.values())
    return dict(
        verdicts=verdicts,
        by_origin=counts,
        categories=categories,
        unique_retrieved=unique,
        submit_requests=requests,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path, nargs="+", help="Oldest first, retests last")
    parser.add_argument(
        "--matrix", type=Path, default=Path("tests/fixtures/search_prompt_matrix.json")
    )
    args = parser.parse_args()
    matrix = json.loads(args.matrix.read_text(encoding="utf-8"))
    runs = (json.loads(path.read_text(encoding="utf-8")) for path in args.runs)
    print(json.dumps(summarize(matrix, runs), indent=2))
