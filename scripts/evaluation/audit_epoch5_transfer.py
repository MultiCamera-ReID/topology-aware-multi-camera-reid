"""Exploratory transfer audit. Private files only, no threshold or model changes."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image
from scripts.evaluation.diagnose_epoch5_gap import (
    LOCAL,
    MODELS,
    ROOT,
    cluster_ci,
    digest,
    load_data,
    read,
)

OUT = ROOT / "epoch5_phase6b2"
SEED = 6202
PART = ROOT / "scout-partitions"


def save(name, data):
    (OUT / name).write_text(
        json.dumps(data, indent=2, allow_nan=False), encoding="utf8"
    )


def sample_pairs(items, seed, count=48):
    rng = np.random.default_rng(seed)
    views = defaultdict(lambda: defaultdict(list))
    for r in items:
        views[r["pid"]][r["camera"]].append(r)
    eligible = sorted(p for p, v in views.items() if len(v) >= 2)
    result = []
    for p in rng.choice(eligible, count, replace=False):
        for c in rng.choice(sorted(views[p]), 2, replace=False):
            pool = views[p][c]
            result.append(pool[rng.integers(len(pool))])
    return result


def table(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def new_sample():
    faculty = PART / "sequence_1_faculty.csv"
    assert (
        digest(faculty)
        == "80c74d02336ce6003ba5efedb80761e367f0e36fd19ec0c52a2cd85b40c30f38"
    )
    assert (
        digest(ROOT / "m17a/development.csv")
        == "e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38"
    )
    dev = table(ROOT / "m17a/development.csv")
    held = load_data("a")[2]
    excluded = {int(r["pid"]) for r in dev + held + table(faculty)}
    seen = {r["sha256"] for r in dev + held + load_data("b")[2]}
    items = table(LOCAL / "preservation/train_candidates.filtered.csv")
    for r in items:
        for key in ("pid", "camera", "frame"):
            r[key] = int(r[key])
    extra = [
        r
        for r in items
        if r["sequence"] == "sequence_1"
        and 8 <= r["camera"] <= 24
        and r["pid"] not in excluded
    ]
    rows = sample_pairs(extra, SEED)
    hashes = {r["sha256"] for r in rows}
    assert len(hashes) == len(rows) and hashes.isdisjoint(seen)
    return rows


def materialize(r):
    if "crop_path" in r:
        path = ROOT / "epoch5_phase6a/crops" / Path(r["crop_path"]).name
    else:
        path = OUT / (r["sha256"] + ".png")
        with ZipFile(LOCAL / "preservation" / r["archive"]) as z:
            raw = z.read(r["path"])
        assert hashlib.sha256(raw).hexdigest() == r["sha256"]
        path.write_bytes(raw)
    assert digest(path) == r["sha256"]
    return path


def encode():
    from app.reid import registry

    registry.STORE = ROOT / "replay05/registry"
    rows = new_sample()
    save("sample.json", rows)
    paths = [materialize(r) for r in rows]
    checks = {}
    for phase in "ab":
        folder, _, _, q, g = load_data(phase)
        checks[phase] = [
            pool[j]
            for pool in (q, g)
            for j in np.linspace(0, len(pool) - 1, 4, dtype=int)
        ]
        paths.extend(materialize(r) for r in checks[phase])
    result = {}
    for model in MODELS:
        mid = read(ROOT / f"epoch5_phase6a/meta_{model}.json")["model_id"]
        encoder = registry.build(registry.verified_model(mid), device="cpu")
        print("Encoding", model, len(paths), flush=True)
        for path in paths:
            with Image.open(path) as im:
                rgb = im.convert("RGB")
                expected = (
                    np.asarray(
                        rgb.resize((128, 256), Image.Resampling.BILINEAR),
                        dtype=np.float32,
                    ).transpose(2, 0, 1)
                    / 127.5
                    - 1
                )
                np.testing.assert_allclose(
                    encoder.transform(rgb).numpy(), expected, atol=2e-7
                )
        x = encoder.encode(paths, batch_size=8)
        assert x.shape == (len(paths), 1280)
        for j, phase in enumerate("ab"):
            old = np.load(ROOT / f"epoch5_phase6{phase}/embeddings_{model}.npy")
            ref = old[[r["index"] for r in checks[phase]]]
            test = x[len(rows) + 8 * j : len(rows) + 8 * (j + 1)]
            result[phase + model] = float(np.max(abs(test - ref)))
            np.testing.assert_allclose(test, ref, atol=1e-5)
        np.save(OUT / f"{model}.npy", x[: len(rows)])
        del encoder
    result["hashes"] = {model: digest(OUT / f"{model}.npy") for model in MODELS}
    save("parity.json", result)
    print(result)


def groups():
    for model in MODELS:
        assert (
            digest(OUT / f"{model}.npy") == read(OUT / "parity.json")["hashes"][model]
        )
    assert read(OUT / "sample.json") == new_sample()
    for name, phase, low in [
        ("s1_0_7", "a", True),
        ("s1_8_24", None, False),
        ("s2_0_7", "b", True),
        ("s2_8_24", "b", False),
    ]:
        if phase:
            folder, path, _, queries, _ = load_data(phase)
            rows = sample_pairs([r for r in queries if (r["camera"] < 8) == low], SEED)
            vectors = {}
            for model in MODELS:
                prior = read(ROOT / "epoch5_phase6b1/summary.json")[phase + "_" + model]
                f = folder / f"embeddings_{model}.npy"
                assert (
                    digest(path) == prior["manifest_sha"]
                    and digest(f) == prior["vectors_sha"]
                )
                vectors[model] = np.load(f)[[r["index"] for r in rows]]
        else:
            rows = read(OUT / "sample.json")
            vectors = {model: np.load(OUT / f"{model}.npy") for model in MODELS}
        for x in vectors.values():
            assert x.shape == (96, 1280) and np.allclose(
                np.linalg.norm(x, axis=1), 1, atol=1e-5
            )
        yield name, rows, vectors


def measure(rows, x):
    """Score both directions of each pair against the same number of other IDs."""
    from scripts.evaluation.diagnose_epoch5_gap import matched_draws

    ids = np.array([r["pid"] for r in rows])
    cams = np.array([r["camera"] for r in rows])
    sim = x @ x.T
    hits = []
    positives = []
    same = []
    chance = []
    negmean = []
    nearest = []
    for j, s in enumerate(sim):
        other = ids != ids[j]
        within = cams == cams[j]
        eligible = ~within
        if sum(eligible & ~other) != 1:
            raise ValueError("Expected exactly one cross-camera positive")
        p, n = matched_draws(
            ids[eligible], ids[j], np.random.default_rng([SEED, j]), repeats=500
        )
        scores = s[eligible]
        top = scores[n].max(axis=1)
        hits.append(float(np.mean(scores[p] > top)))
        positives.append(float(scores[p[0]]))
        nearest.append(float(np.mean(top)))
        negmean.append(float(np.mean(scores[n])))
        same.append(bool(within[other][np.argmax(s[other])]))
        chance.append(float(np.mean(within[other])))
    return dict(
        r1=float(np.mean(hits)),
        ci=cluster_ci(hits, ids),
        positive=float(np.mean(positives)),
        other=float(np.mean(negmean)),
        hardest=float(np.mean(nearest)),
        nearest_same_cam=float(np.mean(same)),
        chance=float(np.mean(chance)),
    ), np.array(hits)


def analyze():
    summary = {}
    for name, rows, vectors in groups():
        result = {"cameras": sorted(set(r["camera"] for r in rows))}
        hits = {}
        for model, x in vectors.items():
            result[model], hits[model] = measure(rows, x)
        result["gain_ci"] = cluster_ci(
            hits["epoch5"] - hits["frozen"], [r["pid"] for r in rows]
        )
        summary[name] = result
        save(name + ".json", rows)
        print(name, result)
    save("analysis.json", summary)


def plot():
    import matplotlib
    from sklearn.manifold import TSNE

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from threadpoolctl import threadpool_limits

    fig, axes = plt.subplots(4, 4, figsize=(14, 14), layout="constrained")
    for axrow, (name, rows, vectors) in zip(axes, groups(), strict=True):
        for k, model in enumerate(MODELS):
            with threadpool_limits(limits=1):
                z = TSNE(
                    perplexity=15, init="random", random_state=SEED, method="exact"
                ).fit_transform(vectors[model])
            for col, field in enumerate(["pid", "camera"]):
                ax = axrow[2 * k + col]
                if field == "pid":
                    for pair in z.reshape(-1, 2, 2):
                        ax.plot(*pair.T, color="#777777", alpha=0.42, lw=0.8)
                c = np.unique([r[field] for r in rows], return_inverse=True)[1]
                ax.scatter(*z.T, c=c, cmap="turbo" if col == 0 else "tab20", s=18)
                ax.set(
                    xticks=[],
                    yticks=[],
                    title=model + " / " + ("identity pairs" if not col else "camera"),
                )
        axrow[0].set_ylabel(name.replace("_", " "), fontsize=13)
    fig.suptitle(
        "Exploratory t-SNE | lines connect annotated pairs | colors local to cohort"
    )
    fig.savefig(OUT / "transfer.png", dpi=140)
    plt.close(fig)


def source_check():
    import os

    source = Path(os.environ.get("SCOUT_IMAGES", "G:/SCOUT_Extracted/scout/images"))
    rows = read(OUT / "sample.json")
    assert rows == new_sample()
    missing = []
    for r in rows:
        path = source / "sequence_1" / f"cam_{r['camera']}/image_{r['frame']}.jpg"
        if not path.is_file():
            missing.append([r["camera"], r["frame"]])
            continue
        assert digest(path) == r["source_sha256"]
        x, y, w, h = [int(r[k]) for k in "xywh"]
        with Image.open(path) as src, Image.open(materialize(r)) as crop:
            np.testing.assert_array_equal(
                src.convert("RGB").crop((x, y, x + w, y + h)), crop
            )
    save(
        "verified.json",
        dict(
            verified=len(rows) - len(missing),
            missing=missing,
            sample=digest(OUT / "sample.json"),
        ),
    )


def panels():
    from PIL import ImageDraw

    pairs = [
        (name, rows[j : j + 2])
        for name, rows, _ in groups()
        for j in range(0, len(rows), 2)
    ]
    np.random.default_rng(6203).shuffle(pairs)
    save("key.json", pairs)
    token = digest(OUT / "key.json")
    with (OUT / "blank.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "key_sha",
                "case",
                "usable_left",
                "usable_right",
                "same_different_uncertain",
                "issue",
            ]
        )
        for i, (_, pair) in enumerate(pairs):
            if i % 48 == 0:
                panel = Image.new("RGB", (960, 8 * 140), "#eeeeee")
                draw = ImageDraw.Draw(panel)
            x = i % 6 * 160
            y = (i % 48) // 6 * 140
            draw.text((x + 4, y + 1), str(i + 1), fill="black")
            for j, r in enumerate(pair):
                with Image.open(materialize(r)) as im:
                    scale = min(76 / im.width, 118 / im.height)
                    thumb = im.resize(
                        (round(im.width * scale), round(im.height * scale))
                    )
                    panel.paste(thumb, (x + j * 78 + (78 - thumb.width) // 2, y + 16))
            if i % 48 == 47:
                panel.save(OUT / f"pairs_{i // 48 + 1}.png")
            w.writerow([token, i + 1, "", "", "", ""])


def visibility():
    flags = read(OUT / "flags.json")
    assert flags["key_sha"] == digest(OUT / "key.json")
    pairs = read(OUT / "key.json")
    marked = flags["empty_side"]
    assert len(set(marked)) == len(marked) and all(1 <= i <= len(pairs) for i in marked)
    excluded = {(pairs[i - 1][0], r["sha256"]) for i in marked for r in pairs[i - 1][1]}
    results = {}
    for name, rows, vectors in groups():
        keep = np.array([(name, r["sha256"]) not in excluded for r in rows])
        assert keep.sum() % 2 == 0 and np.all(keep[::2] == keep[1::2])
        result = dict(pairs_flagged=int((~keep).sum() // 2))
        for model, x in vectors.items():
            _, hits = measure(rows, x)
            result[model] = dict(
                retained=float(hits[keep].mean()),
                flagged=float(hits[~keep].mean()) if (~keep).any() else None,
            )
        results[name] = result
    assert sum(v["pairs_flagged"] for v in results.values()) == len(marked)
    save("sensitivity.json", results)
    print(results)


def reviewer_map(records, key_sha, count):
    result = {}
    for row in records:
        i = int(row["case"])
        if i in result or row["key_sha"] != key_sha:
            raise ValueError("Duplicate case or changed pair key")
        label = row["same_different_uncertain"]
        if label not in ("same", "different", "uncertain"):
            raise ValueError("Missing or invalid identity judgement")
        usable = (row["usable_left"], row["usable_right"])
        if not set(usable) <= {"yes", "no", "uncertain"}:
            raise ValueError("Missing or invalid visibility judgement")
        result[i] = label if usable == ("yes", "yes") else "unusable"
    if set(result) != set(range(1, count + 1)):
        raise ValueError("Incomplete set of reviewed pairs")
    return result


def condition_on_pairs(rows, vectors, allowed):
    keep = np.array([r["sha256"] in allowed for r in rows])
    assert np.all(keep[::2] == keep[1::2])
    stats = {"pairs": int(keep.sum() // 2)}
    for model, x in vectors.items():
        _, hits = measure(rows, x)
        stats[model] = float(hits[keep].mean()) if keep.any() else None
    return stats


def adjudicate():
    key = OUT / "key.json"
    pairs = read(key)
    a, b = [
        reviewer_map(table(OUT / f"reviewer_{i}.csv"), digest(key), len(pairs))
        for i in (1, 2)
    ]
    result = {}
    for name, rows, vectors in groups():
        subset = {i: pair for i, (group, pair) in enumerate(pairs, 1) if group == name}
        assert [r in rows for pair in subset.values() for r in pair] == [True] * 96
        allowed = {
            r["sha256"]
            for i, pair in subset.items()
            if a[i] == b[i] == "same"
            for r in pair
        }
        result[name] = condition_on_pairs(rows, vectors, allowed)
        result[name]["different"] = sum(a[i] == b[i] == "different" for i in subset)
    save("reviewed.json", result)


def verified_only():
    audit = read(OUT / "verified.json")
    assert audit["sample"] == digest(OUT / "sample.json")
    for name, rows, vectors in groups():
        if name == "s1_8_24":
            allowed = set()
            for j in range(0, len(rows), 2):
                pair = rows[j : j + 2]
                if all([r["camera"], r["frame"]] not in audit["missing"] for r in pair):
                    allowed.update(r["sha256"] for r in pair)
            stats = condition_on_pairs(rows, vectors, allowed)
            save("verified_only.json", stats)
            print(stats)


if __name__ == "__main__":
    import argparse

    if not __debug__:
        raise RuntimeError("Run without -O to enforce integrity checks")
    OUT.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    tasks = {
        "adjudicate": adjudicate,
        "verified": verified_only,
        "visibility": visibility,
        "source": source_check,
        "panels": panels,
        "encode": encode,
        "analyze": analyze,
        "plot": plot,
    }
    parser.add_argument("task", choices=tasks)
    tasks[parser.parse_args().task]()
