"""From the patched project root, compare the same existing crops, no DB or image writes."""
import argparse
import collections
import json
from pathlib import Path
import statistics
import sys
import time
import numpy as np


def select(root, limit):
    # Worker file format is <work>-c0-t<tid>-<source_frame>.jpg. Use attempt folder in key.
    tracks = collections.defaultdict(list)
    for path in sorted(root.glob("*.jpg")):
        track, separator, frame = path.stem.rpartition("-")
        if separator and frame.isdigit() and "-t" in track:
            tracks[track].append(path)
    if not tracks:
        raise ValueError("Use ONE completed work-attempt folder directly containing JPEGs")
    return dict(list(tracks.items())[:limit])


def run(tracks, encoder, implementation, size, repeats):
    def bench(n):
        start = time.perf_counter()
        out = implementation(tracks, encoder, n)
        dur = time.perf_counter() - start
        if [k for k, v in out] != list(tracks):
            raise ValueError("Missing or reordered tracks")
        vectors = np.asarray([v for _, v in out], dtype=np.float64)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if vectors.shape != (len(tracks), 1280) or not np.allclose(norms, 1, atol=1e-4):
            raise ValueError("Unexpected descriptor shape or norm")
        return dur, vectors / norms
    times = {0: [], size: []}
    ref = bench(0)[1]
    bench(size)
    worst = 1.
    for i in range(repeats):
        for n in ([size, 0] if i % 2 else [0, size]):
            sec, vec = bench(n)
            times[n].append(sec)
            worst = min(worst, float((ref*vec).sum(axis=1).min()))
    return dict(tracks=len(tracks), images=sum(map(len, tracks.values())),
                seconds_by_batch=times, min_cosine_to_baseline=worst,
                ratio_baseline_to_batch=statistics.median(times[0])/statistics.median(times[size]),
                warning="Matched input test of appearance only. Check labelled retrieval separately.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--size", type=int, default=16, choices=range(1,129), metavar="1..128")
    p.add_argument("--tracks", type=int, default=200)
    p.add_argument("--repeats", type=int, default=3)
    a = p.parse_args()
    if min(a.tracks, a.repeats) < 1:
        p.error("counts must be positive")
    root = a.folder.resolve(strict=True)
    root.relative_to(Path("artifacts/v2_media").resolve())
    tracks = select(root, a.tracks)
    sys.path.insert(0, str(Path.cwd()))
    from scripts.processing import archive_worker as w
    from app.reid.registry import archive_model, fingerprint
    w.load_dotenv()
    model = fingerprint(archive_model())
    encoder = w.load_reid_encoder(model)
    print(json.dumps(dict(model=model, device=w.processing_device(),
                          **run(tracks, encoder, w._appearance_items, a.size, a.repeats)), indent=2))


if __name__ == "__main__":
    main()
