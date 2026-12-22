"""Anonymous journey export for combined and represented variants."""

import gzip
import json
from collections import defaultdict


def histories(out, segments, members, crops, variant="combined"):
    if variant not in ("combined", "represented"):
        raise ValueError("Unsupported journey variant")
    name = "journeys.jsonl" if variant == "combined" else "represented.jsonl"
    if set(members) != {s.key for s in segments}:
        raise ValueError("Incomplete membership")
    groups = defaultdict(list)
    for s in segments:
        groups[members[s.key]].append(s)
    links = defaultdict(list)
    alternatives = defaultdict(list)
    with gzip.open(out / "decisions.jsonl.gz", "rt") as f:
        for line in f:
            row = json.loads(line)
            a, b = row["a"], row["b"]
            score, reason, action = row["variants"][variant]
            if action == "accepted":
                if members[a] != members[b]:
                    raise ValueError("Broken accepted link")
                links[members[a]].append(row)
            else:
                for key, other in ((a, b), (b, a)):
                    choices = alternatives[key]
                    choices.append(
                        dict(other=other, score=score, reason=reason, action=action)
                    )
                    choices.sort(key=lambda x: (-(x["score"] or 0), x["other"]))
                    del choices[3:]

    def order(s):
        return (s.view.start is None, s.view.start, s.key)

    with (out / name).open("w") as f:
        for identity, group in sorted(groups.items()):
            if len(links[identity]) != len(group) - 1:
                raise ValueError("Missing membership evidence")
            timeline = []
            events = []
            for s in sorted(group, key=order):
                status = (
                    "linked"
                    if len(group) > 1
                    else (
                        "no_descriptor"
                        if s.vector is None
                        else "missing_time" if not s.view.timed else "unmatched"
                    )
                )
                timeline.append(
                    dict(
                        key=s.key,
                        **vars(s.view),
                        status=status,
                        alternatives=alternatives[s.key],
                    )
                )
                events.extend(crops.get(s.key, []))
            events.sort(
                key=lambda c: (
                    c["timestamp_us"] is None,
                    c["timestamp_us"],
                    c["key"],
                    c["frame"],
                )
            )
            confidence = min(
                (r["components"]["score"] for r in links[identity]), default=None
            )
            f.write(
                json.dumps(
                    dict(
                        identity=identity,
                        timeline=timeline,
                        crops=events,
                        links=links[identity],
                        confidence=confidence,
                    ),
                    allow_nan=False,
                )
                + "\n"
            )
