"""Estimate camera connectivity from camera-local evidence before association."""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations

import networkx as nx
import numpy as np

from app.pipeline.verify import lines
from app.reid.registry import fingerprint
from app.topology.versions import ESTIMATED, seal

RULES = dict(
    min_observations=3,
    confidence=0.6,
    cosine=0.90,
    margin=0.035,
    independent=3,
    sync_s=0.15,
    shared_s=0.4,
    max_gap_s=120,
)


@dataclass
class Track:
    key: str
    camera: int
    times: list[float]
    entry: str
    exit: str
    vector: np.ndarray


def zone(obs):
    left, _, right, bottom = obs["detection"]["box"]
    x = (left + right) / 2 / obs["width"]
    y = bottom / obs["height"]
    return (
        ("upper", "middle", "lower")[min(2, max(0, int(3 * y)))]
        + "-"
        + ("left", "center", "right")[min(2, max(0, int(3 * x)))]
    )


def reliable(rows, vectors):
    for row in rows:
        if row["key"] not in vectors:
            continue
        obs = [
            o
            for o in row["observations"]
            if o["timestamp_us"] is not None
            and o["detection"]["confidence"] >= RULES["confidence"]
        ]
        times = [o["timestamp_us"] / 1e6 for o in obs]
        if len(times) < RULES["min_observations"] or any(
            b <= a for a, b in zip(times, times[1:], strict=False)
        ):
            continue
        yield Track(
            row["key"],
            row["camera"],
            times,
            zone(obs[0]),
            zone(obs[-1]),
            vectors[row["key"]],
        )


def winners(matrix):
    """Only unique top choices with an absolute floor and runner-up margin."""
    top = matrix.argmax(axis=1)
    best = matrix[np.arange(len(matrix)), top]
    second = np.partition(matrix, -2, axis=1)[:, -2] if matrix.shape[1] > 1 else -1
    return np.where(
        (best >= RULES["cosine"]) & (best - second >= RULES["margin"]), top, -1
    )


def shared(a, b):
    # One-to-one synchronized timestamps, never just intersecting track spans.
    i = j = 0
    times = []
    while i < len(a.times) and j < len(b.times):
        delta = a.times[i] - b.times[j]
        if abs(delta) <= RULES["sync_s"]:
            times.append((a.times[i] + b.times[j]) / 2)
            i += 1
            j += 1
        elif delta < 0:
            i += 1
        else:
            j += 1
    return len(times) >= 3 and times[-1] - times[0] >= RULES["shared_s"] - 1e-6


def candidates(tracks):
    cameras = defaultdict(list)
    for t in sorted(tracks, key=lambda t: t.key):
        cameras[t.camera].append(t)
    matches = nx.Graph()
    for i, j in combinations(sorted(cameras), 2):
        a, b = cameras[i], cameras[j]
        sim = np.stack([t.vector for t in a]) @ np.stack([t.vector for t in b]).T
        reverse = winners(sim.T)
        for k, other in enumerate(winners(sim)):
            if other >= 0 and reverse[other] == k:
                matches.add_edge(a[k].key, b[other].key)
    lookup = {t.key: t for t in tracks}
    for component in nx.connected_components(matches):
        group = sorted(
            (lookup[k] for k in component), key=lambda t: (t.times[0], t.key)
        )
        # A cyclic match involving two tracks on one camera is ambiguous.
        if len({t.camera for t in group}) != len(group):
            continue
        for a, b in combinations(group, 2):
            if not matches.has_edge(a.key, b.key):
                continue
            if shared(a, b):
                yield a, b, None
                yield b, a, None
                continue
            gap = b.times[0] - a.times[-1]
            if not 0 < gap <= RULES["max_gap_s"]:
                continue
            # A -> B -> C contributes no shortcut A -> C.
            if any(
                a.times[-1] < t.times[0] and t.times[-1] < b.times[0] for t in group
            ):
                continue
            yield a, b, gap


def estimate(tracks, cameras, source, config, *, development=False):
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(cameras))
    events = defaultdict(list)
    for a, b, gap in candidates(tracks):
        events[a.camera, b.camera].append((a, b, gap))
    weak = []
    for pair, observations in sorted(events.items()):
        gaps = [gap for _, _, gap in observations if gap is not None]
        simultaneous = len(observations) - len(gaps)
        overlap = simultaneous >= RULES["independent"]
        route = len(gaps) >= RULES["independent"]
        if not (overlap or route):
            weak.append(
                dict(
                    source=pair[0],
                    target=pair[1],
                    transitions=len(gaps),
                    simultaneous=simultaneous,
                )
            )
            continue
        seconds = np.percentile(gaps, [5, 50, 95]).round(6).tolist() if route else None
        spread = seconds and seconds[2] - seconds[0] > max(2, seconds[1])
        support = max(len(gaps), simultaneous)
        graph.add_edge(
            *pair,
            adjacent=True,
            overlap=overlap,
            seconds=seconds,
            transitions=len(gaps),
            simultaneous=simultaneous,
            entry=dict(Counter(b.entry for _, b, g in observations if g is not None)),
            exit=dict(Counter(a.exit for a, _, g in observations if g is not None)),
            uncertainty="high" if support < 6 or spread else "moderate",
            support=support,
        )
    state = (
        "estimated"
        if graph.size()
        else ("single_camera" if len(graph) == 1 else "insufficient_evidence")
    )
    graph.graph.update(
        version=ESTIMATED,
        state=state,
        config=config,
        source=source,
        purpose="development" if development else "exploratory",
        rules=RULES,
        eligible_tracks=len(tracks),
        weak=weak,
    )
    return seal(graph)


def from_run(run, config, *, development=False):
    from app.pipeline.verify import verify

    manifest = json.loads((run / "manifest.json").read_bytes())
    args = manifest["args"]
    if args["dataset"] != "video" or manifest.get("reuse"):
        raise ValueError("Estimate from original video tracking only")
    hashes = verify(run)["hashes"]
    footage = {
        int(camera): v.get("sha256") or v.get("content_sha256", "")
        for camera, v in manifest["inputs"].items()
    }
    files = sorted(footage.values())
    counts = Counter(files)
    duplicates = sorted(c for c, h in footage.items() if h and counts[h] > 1)
    if development and not all(files):
        raise ValueError("Development videos require source checksums")
    source = dict(
        run=args["run_id"],
        inputs=hashes,
        files=files,
        duplicate_cameras=duplicates,
        encoder=fingerprint(manifest["encoder"]),
    )
    with np.load(run / "descriptors.npz", allow_pickle=False) as archive:
        vectors = dict(zip(archive["keys"].tolist(), archive["vectors"], strict=True))
    tracks = [
        t
        for t in reliable(lines(run / "tracklets.jsonl"), vectors)
        if t.camera not in duplicates
    ]
    return estimate(tracks, args["cameras"], source, config, development=development)
