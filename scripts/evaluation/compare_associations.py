"""Check matched Phase 6 and 6.1 controls and summarize changes in accuracy."""

import argparse
import json
from pathlib import Path

from app.association.resolve import VARIANTS, partition


def compare(baseline, candidate):
    def read(folder, name):
        return json.loads((folder / name).read_bytes())

    old, new = [read(p, "association.json") for p in (baseline, candidate)]
    for field in ("inputs", "graph_sha256", "floor", "margin"):
        if old[field] != new[field]:
            raise ValueError(f"Different {field}")
    for p in (baseline, candidate):
        if not read(p, "verification.json")["replay"]:
            raise ValueError("Replay required for both runs")
    a, b = [read(p, "memberships.json") for p in (baseline, candidate)]
    first, second = [read(p, "automatic/report.json") for p in (baseline, candidate)]
    if first["labels"] != second["labels"]:
        raise ValueError("Annotation mismatch")
    for variant in VARIANTS:
        key = "original" if variant == "combined" else variant
        if (
            partition(a[variant]) != partition(b[key])
            or first["metrics"][variant] != second["metrics"][key]
        ):
            raise ValueError(f"Baseline mismatch for {variant}")
    fields = (
        "precision",
        "recall",
        "f1",
        "purity",
        "completeness",
        "consistency",
        "assignment_f1",
    )
    ref = first["metrics"]["combined"]
    changes = {}
    for variant in ("feasible", "represented", "combined"):
        row = second["metrics"][variant]
        if any(row[key] != ref[key] for key in ("predicted", "reference", "matched")):
            raise ValueError("Changed box support")
        changes[variant] = {
            key: (
                100 * (row[key] - ref[key])
                if row[key] is not None and ref[key] is not None
                else None
            )
            for key in fields
        }
    return dict(controls=list(VARIANTS), percentage_point_changes=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    result = compare(args.baseline, args.candidate)
    text = json.dumps(result, indent=2, allow_nan=False)
    (args.candidate / "comparison.json").write_text(text)
    print(text)
