import csv
import json
from collections import Counter, defaultdict

from scripts.data.expanded_metadata import ARCH

roles = ["train_candidates", "evaluation_only"]


def rows(role):
    with (ARCH / f"{role}.csv").open() as f:
        yield from csv.DictReader(f)


def main():
    shared = set.intersection(*({r["sha256"] for r in rows(k)} for k in roles))
    results = {}
    for role in roles:
        seen = set(shared)
        keep = []
        for r in rows(role):
            if r["sha256"] not in seen:
                keep.append(r)
                seen.add(r["sha256"])
        counts = Counter((r["pid"], r["camera"]) for r in keep)
        views = defaultdict(set)
        for (pid, cam), n in counts.items():
            if n >= 3:
                views[pid].add(cam)
        selected = [
            r
            for r in keep
            if len(views[r["pid"]]) >= 2 and r["camera"] in views[r["pid"]]
        ]
        with (ARCH / f"{role}.filtered.csv").open("w", newline="") as out:
            writer = csv.DictWriter(out, fieldnames=list(selected[0]))
            writer.writeheader()
            writer.writerows(selected)
        results[role] = dict(
            images=len(selected),
            ids=len({r["pid"] for r in selected}),
            cameras=len({r["camera"] for r in selected}),
        )
    a, b = [[r["sha256"] for r in rows(k + ".filtered")] for k in roles]
    if len(set(a + b)) != len(a) + len(b):
        raise ValueError("Repeated image")
    print(results)
    (ARCH / "filtered.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
