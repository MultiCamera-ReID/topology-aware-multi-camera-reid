"""Validation-only cross-camera metrics. Retain every matched and unmatched box."""

from collections import Counter, defaultdict
from itertools import combinations

import numpy as np
from scipy.optimize import linear_sum_assignment

from app.evaluation.tracking import iou


def match_frame(refs, predictions):
    if not refs or not predictions:
        return []
    sim = iou([box for _, box in refs], [box for _, box in predictions])
    # Maximize the number above threshold, then their total IoU.
    valid = sim >= 0.5
    a, b = linear_sum_assignment(valid * (sim + min(sim.shape) + 1), maximize=True)
    return [
        (predictions[j][0], refs[i][0])
        for i, j in zip(a, b, strict=True)
        if valid[i, j]
    ]


def dot(a, b):
    return sum(value * b.get(key, 0) for key, value in a.items())


def ratio(a, b):
    return a / b if b else None


def metrics(members, cameras, counts, hits, truth):
    """counts is predicted support per track. hits maps track to PID counts."""
    if set(members) != set(cameras) or set(members) != set(counts):
        raise ValueError("Incomplete assignment")
    ref = sum(truth.values(), Counter())
    assigned = defaultdict(Counter)
    predicted = defaultdict(Counter)
    joint = defaultdict(Counter)
    by_id = defaultdict(set)
    for key, gid in members.items():
        cam = cameras[key]
        predicted[cam][gid] += counts[key]
        assigned[gid].update(hits[key])
        by_id[gid].add(cam)
        for pid, n in hits[key].items():
            joint[cam][gid, pid] += n
    p = sum(counts.values())
    r = sum(ref.values())
    labels = sorted(ref)
    ids = sorted(assigned)
    matrix = np.zeros((len(ids), len(labels)), dtype=np.int64)
    cols = {pid: i for i, pid in enumerate(labels)}
    for i, gid in enumerate(ids):
        for pid, n in assigned[gid].items():
            matrix[i, cols[pid]] = n
    rows, columns = linear_sum_assignment(matrix, maximize=True)
    correct = int(matrix[rows, columns].sum())
    multi = [pid for pid in labels if sum(t[pid] > 0 for t in truth.values()) > 1]
    complete = sum(int(matrix[:, cols[pid]].max(initial=0)) for pid in multi)
    linked = [g for g in ids if len(by_id[g]) > 1]
    pairs = {}
    for a, b in combinations(sorted(truth), 2):
        tp = dot(joint[a], joint[b])
        proposed = dot(predicted[a], predicted[b])
        expected = dot(truth[a], truth[b])
        pairs[f"{a}-{b}"] = dict(
            tp=tp,
            proposed=proposed,
            expected=expected,
            f1=ratio(2 * tp, proposed + expected),
        )
    tp, proposed, expected = (
        sum(x[k] for x in pairs.values()) for k in ("tp", "proposed", "expected")
    )
    return dict(
        identities=len(ids),
        linked=len(linked),
        predicted=p,
        reference=r,
        matched=int(matrix.sum()),
        optimal_correct=correct,
        precision=ratio(tp, proposed),
        recall=ratio(tp, expected),
        f1=ratio(2 * tp, proposed + expected),
        false_pairs=proposed - tp,
        missed_pairs=expected - tp,
        false_merges=sum(len(x) > 1 for x in assigned.values()),
        splits=int(((matrix > 0).sum(axis=0) > 1).sum()),
        purity=ratio(int(matrix.max(axis=1, initial=0).sum()), p),
        completeness=ratio(complete, sum(ref[pid] for pid in multi)),
        consistency=ratio(
            sum(
                len(assigned[g]) == 1
                and all(
                    sum(n for (identity, _), n in joint[c].items() if identity == g) > 0
                    for c in by_id[g]
                )
                for g in linked
            ),
            len(linked),
        ),
        assignment_f1=ratio(2 * correct, p + r),
        pairs=pairs,
    )


def review_cases(members, cameras, hits):
    """Rank cross-camera errors by matched box support, withholding reference IDs."""
    cases = defaultdict(list)
    for a, b in combinations(sorted(k for k in members if len(hits[k]) == 1), 2):
        if cameras[a] == cameras[b]:
            continue
        linked = members[a] == members[b]
        if linked == (hits[a].keys() == hits[b].keys()):
            continue
        reason = "false_link" if linked else "missed_link"
        cases[reason].append(
            dict(a=a, b=b, support=min(hits[a].total(), hits[b].total()))
        )
    for items in cases.values():
        items.sort(key=lambda item: -item["support"])
    return cases


def changes(baseline, other, cameras, hits):
    def links(m):
        groups = defaultdict(list)
        for k, g in sorted(m.items()):
            groups[g].append(k)
        return {
            (a, b)
            for keys in groups.values()
            for a, b in combinations(keys, 2)
            if cameras[a] != cameras[b]
        }

    before, after = links(baseline), links(other)
    result = defaultdict(list)
    for a, b in sorted(before ^ after):
        added = (a, b) in after
        if len(hits[a]) != 1 or len(hits[b]) != 1:
            status = "uncertain"
        else:
            same = set(hits[a]) == set(hits[b])
            status = "correction" if same == added else "regression"
        result[status].append(dict(a=a, b=b, added=added))
    return result
