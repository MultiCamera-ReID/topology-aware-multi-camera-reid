"""Post-hoc Phase 6B.1 diagnostics. No training, policy fitting or benchmark writes."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path("artifacts")
OUT = ROOT / "epoch5_phase6b1"
LOCAL = Path.home() / "SCOUT_local"
SEED = 6101
MODELS = ("frozen", "epoch5")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, data):
    (OUT / name).write_text(
        json.dumps(data, indent=2, allow_nan=False), encoding="utf8"
    )


def rank(sim, match):
    order = np.argsort(-sim, kind="stable")
    pos = np.flatnonzero(match[order]) + 1
    if not len(pos):
        raise ValueError("Missing cross-camera positive")
    return int(pos[0]), float(np.mean(np.arange(1, len(pos) + 1) / pos))


def summarize(rows):
    a = np.array(rows)
    return dict(
        n=len(a),
        r1=float(np.mean(a[:, 0] == 1)),
        r5=float(np.mean(a[:, 0] <= 5)),
        mAP=float(a[:, 1].mean()),
    )


def matched_draws(ids, positive, rng, repeats=200, competitors=40):
    """Random positive and one crop each from distinct other identities."""
    order = np.argsort(ids)
    labels, starts, counts = np.unique(
        ids[order], return_index=True, return_counts=True
    )
    other = np.flatnonzero(labels != positive)
    if len(other) < competitors or positive not in labels:
        raise ValueError("Insufficient eligible identities")
    pick = rng.choice(np.flatnonzero(ids == positive), repeats)
    indices = rng.random((repeats, len(other))).argsort(axis=1)[:, :competitors]
    groups = other[indices]
    return pick, order[starts[groups] + rng.integers(counts[groups])]


def size_control(scores, match, negatives, k):
    """Exact expected hits with k uniform negatives without replacement."""
    best = np.max(scores[match])
    others = scores[negatives]
    if k > len(others):
        raise ValueError("Not enough negatives")
    # Break exact ties using the same stable gallery order as the official run.
    first = np.flatnonzero(match & (scores == best))[0]
    beat = np.count_nonzero(
        (others > best) | ((others == best) & (np.flatnonzero(negatives) < first))
    )
    return (
        float(np.prod(1 - beat / np.arange(len(others), len(others) - k, -1)))
        if len(others) - beat >= k
        else 0.0
    )


def group_views(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["pid"], r["camera"]].append(r)
    return {
        k: [r["index"] for r in sorted(v, key=lambda a: a["frame"])]
        for k, v in groups.items()
    }


def load_data(phase):
    folder = ROOT / f"epoch5_phase6{phase}"
    path = folder / ("query_gallery_manifest.json" if phase == "a" else "manifest.json")
    data = read(path)
    rows = data["all" if phase == "a" else "items"]
    if phase == "b":
        audit = read(ROOT / "phase6b_source_check/drive-check.json")
        assert audit["manifest_sha256"] == digest(path) and not audit["errors"]
        assert audit["counts"]["crop_pixels_match"] == len(rows)
    q = [i for i in rows if i["role"] == "query"]
    g = [i for i in rows if i["role"] == "gallery"]
    assert [i["index"] for i in rows] == list(range(len(rows)))
    assert len({r["sha256"] for r in rows}) == len(rows)
    assert (len(q), len(g)) == ((232, 464) if phase == "a" else (637, 1874))
    return folder, path, rows, q, g


def diagnose(phase, model):
    folder, path, rows, q, g = load_data(phase)
    file = folder / f"embeddings_{model}.npy"
    x = np.load(file, allow_pickle=False)
    assert x.shape == (len(rows), 1280) and np.allclose(
        np.linalg.norm(x, axis=1), 1, atol=1e-4
    )
    meta = read(folder / f"meta_{model}.json")
    ref = {v["query_index"]: v for v in read(folder / f"rankings_{model}.json")}
    sim = x[[i["index"] for i in q]] @ x[[i["index"] for i in g]].T
    cams = np.array([i["camera"] for i in g])
    ids = np.array([i["pid"] for i in g])
    closed = np.array([i.get("subset") != "distractor" for i in g])
    views = group_views(q + g)
    groups = defaultdict(list)
    controls = defaultdict(list)
    details = []
    for i, s in zip(q, sim, strict=True):
        cam, pid, idx = i["camera"], i["pid"], i["index"]
        elig = cams != cam
        pos = elig & (ids == pid)
        neg = elig & (ids != pid)
        result = rank(s[elig], pos[elig])
        assert result[0] == ref[idx]["first_hit_rank"]
        groups["official"].append(result)
        keep = elig & closed
        groups["no_distractors"].append(rank(s[keep], pos[keep]))
        rng = np.random.default_rng([SEED, idx])
        p, n = matched_draws(ids[keep], pid, rng)
        ss = s[keep]
        controls["one_positive_40_other_ids"].append(
            float(np.mean(ss[p] > ss[n].max(axis=1)))
        )
        controls["one_positive_vs_one_negative"].append(
            float(np.mean(ss[p] > ss[n[:, 0]]))
        )
        controls["all_positive_300_negative_crops"].append(
            size_control(s, pos, neg, 300)
        )
        controls["best_positive"].append(float(s[pos].max()))
        controls["best_negative"].append(float(s[neg].max()))
        controls["positives"].append(int(pos.sum()))
        controls["eligible"].append(int(elig.sum()))
        if phase == "a":
            continue
        controls["gallery464"].append(size_control(s, pos, neg, 464 - int(pos.sum())))
        groups["query_8_24" if cam >= 8 else "query_0_7"].append(result)
        bucket = (
            "height_small"
            if i["h"] < 82
            else "height_medium"
            if i["h"] < 184
            else "height_large"
        )
        groups[bucket].append(result)
        for start, end in [(0, 7), (8, 24)]:
            mask = elig & (cams >= start) & (cams <= end)
            if (pos & mask).any():
                groups[f"q{'new' if cam >= 8 else 'old'}_g{start}_{end}"].append(
                    rank(s[mask], pos[mask])
                )
        order = np.flatnonzero(elig)[np.argsort(-s[elig], kind="stable")]
        best = order[0]
        hit = order[np.flatnonzero(pos[order])[0]]
        assert g[best]["pid"] == ref[idx]["top1_pid"]
        # Fixed epoch 5 policy on the two best raw scores. No IDs in the decision.
        high = bool(s[best] >= 0.94 and s[best] - s[order[1]] >= 0.02)
        if model == "epoch5":
            assert high == (ref[idx]["op_tier"] == "high")
        details.append(
            dict(
                idx=idx,
                top=g[best]["index"],
                positive=g[hit]["index"],
                rank=result[0],
                high=high,
                distractor=bool(not closed[best]),
                pid=pid,
                suppressed=bool(
                    s[best] >= 0.94 and not high and ids[best] == ids[order[1]]
                ),
            )
        )
    if phase == "b":
        gallery = x[[i["index"] for i in g]]
        idx = np.array([views[i["pid"], i["camera"]] for i in q])
        assert idx.shape == (637, 3) and all(
            i["index"] == v[0] for i, v in zip(q, idx, strict=True)
        )
        mean = x[idx].mean(axis=1)
        for name, vec in [
            ("middle", x[idx[:, 1]]),
            ("last", x[idx[:, 2]]),
            ("mean_query", mean / np.linalg.norm(mean, axis=1, keepdims=True)),
        ]:
            for i, s in zip(q, vec @ gallery.T, strict=True):
                mask = cams != i["camera"]
                groups[name].append(rank(s[mask], ids[mask] == i["pid"]))
        for a, b in [("official", "mean_query"), ("official", "middle")]:
            delta = np.array(
                [
                    int(v[0] == 1) - int(u[0] == 1)
                    for u, v in zip(groups[a], groups[b], strict=True)
                ]
            )
            controls[b + "_gain"] = delta.tolist()
    result = {k: summarize(v) for k, v in groups.items()}
    official = read(folder / "metrics.json")[model]
    for name, key in [("r1", "rank_1"), ("mAP", "mAP")]:
        assert abs(result["official"][name] - official[key]) < 1e-5
    summary = {}
    for name, values in controls.items():
        summary[name] = float(
            np.median(values)
            if name in ("best_positive", "best_negative", "positives", "eligible")
            else np.mean(values)
        )
        if name.endswith("_gain") or name == "one_positive_40_other_ids":
            summary[name + "_ci"] = cluster_ci(values, [i["pid"] for i in q])
    return dict(
        groups=result,
        controls=summary,
        model_id=meta["model_id"],
        preprocessing=meta["preprocessing"],
        manifest_sha=digest(path),
        vectors_sha=digest(file),
    ), details


def cluster_ci(values, pids):
    ix = np.unique(pids, return_inverse=True)[1]
    total = np.bincount(ix, weights=values)
    count = np.bincount(ix)
    draw = np.random.default_rng(SEED).integers(len(count), size=(5000, len(count)))
    return np.quantile(total[draw].sum(1) / count[draw].sum(1), [0.025, 0.975]).tolist()


def overlap(box, others):
    x, y, w, h = box
    largest = 0
    for a, b, c, d in others:
        width = max(0, min(x + w, a + c) - max(x, a))
        height = max(0, min(y + h, b + d) - max(y, b))
        largest = max(largest, width * height / (w * h))
    return largest


def crowding(rows, details):
    # Check original boxes against the frame annotations. Intersection is a proxy
    # for crowded crops; it cannot tell which person is in front.
    by_cam = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_cam[r["camera"]][r["frame"]].append(r)
    wanted = {r["sha256"]: r for r in rows}
    boxes = {}
    with (LOCAL / "preservation/evaluation_only.csv").open(newline="") as stream:
        for r in csv.DictReader(stream):
            if r["sha256"] in wanted:
                item = wanted[r["sha256"]]
                boxes[item["index"]] = tuple(int(r[k]) for k in ("x", "y", "w", "h"))
    ratios = {}
    for cam, frames in by_cam.items():
        mot = LOCAL / f"annotations/mot_format/sequence_2/cam_{cam}.txt"
        src = defaultdict(list)
        with mot.open() as stream:
            for line in stream:
                f, pid, *b = line.split(",", 6)
                if int(f) in frames:
                    src[int(f)].append(
                        (int(pid), tuple(int(float(value)) for value in b[:4]))
                    )
        for frame, items in frames.items():
            for r in items:
                j = r["index"]
                assert (r["pid"], boxes[j]) in src[frame]
                ratios[j] = overlap(
                    boxes[j], [b for p, b in src[frame] if p != r["pid"]]
                )

    def cohort(cases):
        return [len(cases), sum(d["rank"] == 1 for d in cases)]

    def split(d):
        return ratios[d["idx"]] >= 0.5

    qualifying = defaultdict(list)
    for i in rows:
        if i["role"] == "gallery":
            qualifying[i["pid"]].append(i)
    clean = []
    for d in details:
        q = rows[d["idx"]]
        if not split(d) and any(
            i["camera"] != q["camera"] and ratios[i["index"]] < 0.5
            for i in qualifying[q["pid"]]
        ):
            clean.append(d)
    return dict(
        boxes_verified=len(ratios),
        overlap_half_query=cohort([d for d in details if split(d)]),
        below_half_query=cohort([d for d in details if not split(d)]),
        below_half_both_available=cohort(clean),
    )


def review(rows, cases):
    """Blinded diagnostic panels. Keep the key separate from the review template."""
    rng = np.random.default_rng(SEED)
    wrong = [d for d in cases if d["rank"] != 1]
    flagged = [d for d in wrong if d["high"]]
    other = [d for d in wrong if not d["high"]]
    sample = flagged + [other[j] for j in rng.choice(len(other), 30, replace=False)]
    rng.shuffle(sample)
    keys = []
    with (OUT / "blind_template.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "row",
                "query_usable",
                "A_same_different_uncertain",
                "B_same_different_uncertain",
                "notes",
            ]
        )
        for j, d in enumerate(sample):
            if j % 6 == 0:
                panel = Image.new("RGB", (480, 6 * 164), "#eeeeee")
                draw = ImageDraw.Draw(panel)
            top_first = bool(rng.integers(2))
            left, right = (
                (d["top"], d["positive"]) if top_first else (d["positive"], d["top"])
            )
            y = (j % 6) * 164
            for col, idx in enumerate([d["idx"], left, right]):
                item = rows[idx]
                with ZipFile(LOCAL / "preservation" / item["archive"]) as z:
                    with z.open(item["path"]) as fp, Image.open(fp) as im:
                        im = im.convert("RGB")
                        scale = min(148 / im.width, 140 / im.height)
                        im = im.resize(
                            (round(im.width * scale), round(im.height * scale))
                        )
                        panel.paste(im, (col * 160 + (160 - im.width) // 2, y + 18))
                draw.text(
                    (col * 160 + 5, y + 1),
                    [f"Case {j + 1} query", "A", "B"][col],
                    fill="black",
                )
            if j % 6 == 5 or j == len(sample) - 1:
                panel.save(OUT / f"review_{j // 6 + 1}.png")
            keys.append(
                dict(
                    row=j + 1,
                    query=d["idx"],
                    A=left,
                    B=right,
                    top="A" if top_first else "B",
                    high=d["high"],
                )
            )
            writer.writerow([j + 1, "", "", "", ""])
    save("review_key.json", keys)


def screen():
    """Random query-only visual audit, shuffled independently of retrieval scores."""
    rng = np.random.default_rng(6199)
    audit = []
    for phase in ("a", "b"):
        q = load_data(phase)[3]
        audit.extend((phase, q[i]) for i in rng.choice(len(q), 100, replace=False))
    rng.shuffle(audit)
    key = []
    for j, (phase, item) in enumerate(audit):
        if j % 100 == 0:
            panel = Image.new("RGB", (800, 1180), "#eeeeee")
            draw = ImageDraw.Draw(panel)
        y = j % 100 // 10 * 118
        x = j % 10 * 80
        if phase == "a":
            with Image.open(
                ROOT / "epoch5_phase6a/crops" / Path(item["crop_path"]).name
            ) as im:
                crop = im.convert("RGB")
        else:
            with ZipFile(LOCAL / "preservation" / item["archive"]) as z:
                with z.open(item["path"]) as fp, Image.open(fp) as im:
                    crop = im.convert("RGB")
        scale = min(78 / crop.width, 100 / crop.height)
        crop = crop.resize((round(crop.width * scale), round(crop.height * scale)))
        panel.paste(crop, (x + (80 - crop.width) // 2, y + 16))
        draw.text((x + 5, y + 1), str(j + 1), fill="black")
        key.append([phase, item["index"]])
        if j % 100 == 99:
            panel.save(OUT / f"screen_{j // 100 + 1}.png")
    save("screen_key.json", key)


def screen_summary(key, cases, flags):
    """Count only pre-recorded visibility flags. Leave rankings unchanged."""
    if len(set(flags)) != len(flags) or any(i < 1 or i > len(key) for i in flags):
        raise ValueError("Invalid screen rows")
    selected = [key[i - 1] for i in flags]
    hits = {d["idx"] for d in cases if d["rank"] == 1}
    return dict(
        no_clear_person={
            phase: sum(p == phase for p, _ in selected) for phase in ("a", "b")
        },
        flagged_b_hits=sum(p == "b" and idx in hits for p, idx in selected),
    )


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enforce benchmark checks")
    OUT.mkdir(exist_ok=True)
    summary = {}
    for phase in ("a", "b"):
        for model in MODELS:
            stats, details = diagnose(phase, model)
            summary[phase + "_" + model] = stats
            if phase == "b":
                assert stats["model_id"] == summary["a_" + model]["model_id"]
                assert stats["preprocessing"] == summary["a_" + model]["preprocessing"]
                save(model + "_cases.json", details)
    rows = load_data("b")[2]
    summary["crowding"] = crowding(rows, details)
    review(rows, details)
    screen()
    flags_path = OUT / "screen_flags.json"
    if flags_path.exists():
        flags = read(flags_path)
        key_path = OUT / "screen_key.json"
        assert flags["key_sha256"] == digest(key_path), "Screen order changed"
        summary["screen"] = screen_summary(
            read(key_path), details, flags["no_clear_person"]
        )
    save("summary.json", summary)


if __name__ == "__main__":
    main()
