"""Comprehensive, reproducible Phase 4 A/B evaluator for CLIP-ReID epoch 5.

Compares control (base/frozen) vs candidate (epoch 5) using identical frozen
fixtures, tracks, crops, topology graph, and evaluation protocols. Produces
JSON metrics, CSV comparison tables, and markdown summary without fabricating
unavailable metrics.
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx
import numpy as np
import yaml
from app.association.resolve import MARGIN, MIN_SCORE, Segment, resolve
from app.reid.metrics import retrieval
from app.reid.search import AppearanceIndex, unit
from app.topology.scoring import View, score


def load_graph(path: Path, cameras: list[int]) -> nx.DiGraph:
    raw = json.loads(path.read_text(encoding="utf-8"))
    graph = nx.DiGraph()
    meta = dict(raw.get("graph", {}))
    graph.graph.update(meta)
    cam_set = set(cameras)
    for node in raw.get("nodes", []):
        if node["id"] in cam_set:
            graph.add_node(node["id"], **{k: v for k, v in node.items() if k != "id"})
    for edge in raw.get("edges", []):
        if edge["source"] in cam_set and edge["target"] in cam_set:
            attrs = {k: v for k, v in edge.items() if k not in ("source", "target")}
            graph.add_edge(edge["source"], edge["target"], **attrs)
    return graph


def binary_roc_auc(pos_scores: np.ndarray, neg_scores: np.ndarray) -> float | None:
    if len(pos_scores) == 0 or len(neg_scores) == 0:
        return None
    # Exact rank-based Mann-Whitney U statistic.
    all_scores = np.concatenate([pos_scores, neg_scores])
    order = np.argsort(all_scores, kind="mergesort")
    ranks = np.empty(len(all_scores), dtype=np.float64)
    n = len(all_scores)
    i = 0
    while i < n:
        j = i + 1
        while j < n and all_scores[order[j]] == all_scores[order[i]]:
            j += 1
        avg_rank = 0.5 * (i + j - 1) + 1.0
        ranks[order[i:j]] = avg_rank
        i = j
    pos_rank_sum = ranks[: len(pos_scores)].sum()
    np_ = float(len(pos_scores))
    nn_ = float(len(neg_scores))
    return float((pos_rank_sum - np_ * (np_ + 1.0) / 2.0) / (np_ * nn_))


def pair_distribution(
    vectors: np.ndarray,
    tracks: list[dict],
) -> dict:
    labeled_idx = [i for i, t in enumerate(tracks) if t["gt_pid"] is not None]
    if len(labeled_idx) < 2:
        return {"positive_pairs": 0, "negative_pairs": 0}
    mat = vectors[labeled_idx] @ vectors[labeled_idx].T
    np.clip(mat, -1.0, 1.0, out=mat)
    pos_vals = []
    neg_vals = []
    hard_negatives = []
    for a in range(len(labeled_idx)):
        ta = tracks[labeled_idx[a]]
        for b in range(a + 1, len(labeled_idx)):
            tb = tracks[labeled_idx[b]]
            if ta["camera"] == tb["camera"]:
                continue
            sim = float(mat[a, b])
            if ta["gt_pid"] == tb["gt_pid"]:
                pos_vals.append(sim)
            else:
                neg_vals.append(sim)
                hard_negatives.append(
                    (
                        sim,
                        ta["key"],
                        tb["key"],
                        ta["gt_pid"],
                        tb["gt_pid"],
                        ta["camera"],
                        tb["camera"],
                    )
                )
    pos = np.asarray(pos_vals, dtype=np.float64)
    neg = np.asarray(neg_vals, dtype=np.float64)

    def stats(arr: np.ndarray) -> dict:
        if len(arr) == 0:
            return {"count": 0}
        return {
            "count": int(len(arr)),
            "mean": float(arr.mean()),
            "std": float(arr.std(ddof=0)),
            "median": float(np.median(arr)),
            "p5": float(np.percentile(arr, 5)),
            "p95": float(np.percentile(arr, 95)),
            "min": float(arr.min()),
            "max": float(arr.max()),
        }

    cohens_d = None
    if len(pos) > 1 and len(neg) > 1:
        pooled_std = np.sqrt(0.5 * (pos.var(ddof=1) + neg.var(ddof=1)))
        if pooled_std > 1e-12:
            cohens_d = float((pos.mean() - neg.mean()) / pooled_std)

    hard_negatives.sort(key=lambda x: -x[0])
    top_hard = [
        {
            "cosine": round(sim, 5),
            "track_a": ka,
            "track_b": kb,
            "pid_a": pa,
            "pid_b": pb,
            "cam_a": ca,
            "cam_b": cb,
        }
        for sim, ka, kb, pa, pb, ca, cb in hard_negatives[:15]
    ]
    return {
        "positive": stats(pos),
        "negative": stats(neg),
        "mean_gap": float(pos.mean() - neg.mean()) if len(pos) and len(neg) else None,
        "cohens_d": cohens_d,
        "roc_auc": binary_roc_auc(pos, neg),
        "hard_negatives": top_hard,
    }


def evaluate_retrieval_pool(
    vectors: np.ndarray,
    tracks: list[dict],
    indices: list[int],
    *,
    cos_threshold: float,
    cos_margin: float,
) -> dict:
    """Evaluate cross-camera track retrieval and thresholded acceptance/rejection."""
    if not indices:
        return {"queries": 0}
    sub_tracks = [tracks[i] for i in indices]
    sub_vecs = vectors[indices]
    cams_by_pid: dict[int, set[int]] = defaultdict(set)
    for t in sub_tracks:
        if t["gt_pid"] is not None:
            cams_by_pid[t["gt_pid"]].add(t["camera"])

    # Only labeled tracks whose PID appears in >= 2 cameras have cross-cam positives.
    q_local = [
        i
        for i, t in enumerate(sub_tracks)
        if t["gt_pid"] is not None and len(cams_by_pid[t["gt_pid"]]) >= 2
    ]
    if not q_local:
        return {"queries": 0, "gallery": len(sub_tracks)}

    # Full cross-camera gallery includes ALL tracks in the pool (labeled + distractors).
    # Use sentinel PID=-1 for unlabeled tracks so they count as negatives/distractors.
    gallery_records = [
        (
            t["key"],
            t["gt_pid"] if t["gt_pid"] is not None else -1 - j,
            t["camera"],
            t["start_frame"],
        )
        for j, t in enumerate(sub_tracks)
    ]
    query_records = [gallery_records[i] for i in q_local]
    scores_all = np.clip(sub_vecs[q_local] @ sub_vecs.T, -1.0, 1.0)
    ret = retrieval(scores_all, query_records, gallery_records)

    # Also compute per-query ranks, per-camera accuracy, per-camera-pair accuracy,
    # and binary decision metrics at (cos_threshold, cos_margin).
    tp = fp = fn = 0
    per_cam = defaultdict(lambda: {"r1": 0, "total": 0})
    per_pair = defaultdict(lambda: {"r1": 0, "total": 0})
    per_pid = defaultdict(lambda: {"r1": 0, "ap_sum": 0.0, "total": 0})
    query_details = []

    for row_idx, qi in enumerate(q_local):
        t = sub_tracks[qi]
        row = scores_all[row_idx]
        cross = [
            j
            for j in np.argsort(-row, kind="stable")
            if sub_tracks[j]["camera"] != t["camera"]
        ]
        if not cross:
            continue
        hits = [sub_tracks[j]["gt_pid"] == t["gt_pid"] for j in cross]
        positions = np.flatnonzero(hits) + 1
        r1 = bool(hits[0])
        ap = float(np.mean(np.arange(1, len(positions) + 1) / positions))
        best_j = cross[0]
        best_score = float(row[best_j])
        second_score = float(row[cross[1]]) if len(cross) > 1 else -1.0
        accepted = (
            best_score >= cos_threshold and (best_score - second_score) >= cos_margin
        )
        if accepted:
            if r1:
                tp += 1
            else:
                fp += 1
        else:
            fn += 1

        per_cam[t["camera"]]["total"] += 1
        per_cam[t["camera"]]["r1"] += int(r1)
        per_pid[t["gt_pid"]]["total"] += 1
        per_pid[t["gt_pid"]]["r1"] += int(r1)
        per_pid[t["gt_pid"]]["ap_sum"] += ap

        # Directed camera pairs where ground truth exists in target camera.
        target_cams = sorted(cams_by_pid[t["gt_pid"]] - {t["camera"]})
        for tc in target_cams:
            tc_idx = [j for j in cross if sub_tracks[j]["camera"] == tc]
            if tc_idx:
                pair_r1 = sub_tracks[tc_idx[0]]["gt_pid"] == t["gt_pid"]
                key = f"{t['camera']}->{tc}"
                per_pair[key]["total"] += 1
                per_pair[key]["r1"] += int(pair_r1)

        query_details.append(
            {
                "track_key": t["key"],
                "pid": t["gt_pid"],
                "camera": t["camera"],
                "r1": r1,
                "ap": ap,
                "top1_score": best_score,
                "top2_score": second_score,
                "accepted": accepted,
                "top1_correct": r1,
                "tags": t["difficulty_tags"],
            }
        )

    # Absent-person rejection: labeled tracks whose PID appears in ONLY ONE camera.
    absent_local = [
        i
        for i, t in enumerate(sub_tracks)
        if t["gt_pid"] is not None and len(cams_by_pid[t["gt_pid"]]) == 1
    ]
    absent_fp = absent_tn = 0
    absent_top1_scores = []
    if absent_local:
        absent_scores = np.clip(sub_vecs[absent_local] @ sub_vecs.T, -1.0, 1.0)
        for row_idx, ai in enumerate(absent_local):
            t = sub_tracks[ai]
            row = absent_scores[row_idx]
            cross = [
                j
                for j in np.argsort(-row, kind="stable")
                if sub_tracks[j]["camera"] != t["camera"]
            ]
            if not cross:
                continue
            best_score = float(row[cross[0]])
            second_score = float(row[cross[1]]) if len(cross) > 1 else -1.0
            absent_top1_scores.append(best_score)
            accepted = (
                best_score >= cos_threshold
                and (best_score - second_score) >= cos_margin
            )
            if accepted:
                absent_fp += 1
            else:
                absent_tn += 1

    # Combined binary precision/recall/F1/FAR/FRR on genuine queries + absent queries.
    total_fp = fp + absent_fp
    precision = tp / (tp + total_fp) if (tp + total_fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0
        else 0.0
    )
    frr = fn / (tp + fn) if (tp + fn) > 0 else 0.0
    far_absent = (
        absent_fp / (absent_fp + absent_tn) if (absent_fp + absent_tn) > 0 else None
    )
    far_wrong_accept = fp / len(q_local) if q_local else 0.0

    # Difficult-case breakdown.
    tag_metrics = {}
    all_tags = sorted({tag for d in query_details for tag in d["tags"]})
    for tag in all_tags:
        sub = [d for d in query_details if tag in d["tags"]]
        tag_metrics[tag] = {
            "queries": len(sub),
            "rank_1": float(np.mean([d["r1"] for d in sub])),
            "mAP": float(np.mean([d["ap"] for d in sub])),
        }

    return {
        "queries": ret["queries"],
        "gallery": len(sub_tracks),
        "unique_query_pids": len(per_pid),
        "absent_queries": absent_fp + absent_tn,
        "rank_1": ret["rank_1"],
        "rank_5": ret["rank_5"],
        "rank_10": ret["rank_10"],
        "mAP": ret["mAP"],
        "operating_point": {
            "cosine_threshold": cos_threshold,
            "cosine_margin": cos_margin,
            "tp": tp,
            "fp_wrong_identity": fp,
            "fp_absent_person": absent_fp,
            "fn": fn,
            "tn_absent_rejected": absent_tn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "false_rejection_rate": frr,
            "wrong_accept_rate_on_queries": far_wrong_accept,
            "absent_false_accept_rate": far_absent,
            "absent_rejection_rate": (
                absent_tn / (absent_fp + absent_tn)
                if (absent_fp + absent_tn) > 0
                else None
            ),
        },
        "absent_top1_mean": (
            float(np.mean(absent_top1_scores)) if absent_top1_scores else None
        ),
        "per_camera": {
            str(c): {"queries": v["total"], "rank_1": v["r1"] / v["total"]}
            for c, v in sorted(per_cam.items())
        },
        "per_camera_pair": {
            k: {"queries": v["total"], "rank_1": v["r1"] / v["total"]}
            for k, v in sorted(per_pair.items())
        },
        "per_difficulty_tag": tag_metrics,
        "per_pid": {
            str(p): {
                "queries": v["total"],
                "rank_1": v["r1"] / v["total"],
                "mAP": v["ap_sum"] / v["total"],
            }
            for p, v in sorted(per_pid.items())
        },
        "_query_details": query_details,
    }


def evaluate_association(
    vectors: np.ndarray,
    tracks: list[dict],
    graph: nx.DiGraph,
    model_label: str,
) -> dict:
    """Compare appearance-only vs topology-aware cross-camera association."""
    segments = [
        Segment(
            key=t["key"],
            run=model_label,
            encoder=model_label,
            view=View(t["camera"], t["start_us"] / 1e6, t["end_us"] / 1e6),
            vector=vectors[i],
        )
        for i, t in enumerate(tracks)
    ]
    n = len(segments)
    variant_opts = {
        "appearance": {},
        "generic": {"generic": True},
        "adjacency": {"adjacency": True},
        "timing": {"timing": True},
        "combined": {"generic": True, "adjacency": True, "timing": True},
    }
    matrices = {
        name: np.full((n, n), -np.inf, dtype=np.float32) for name in variant_opts
    }
    for i in range(n):
        a = segments[i]
        for j in range(i + 1, n):
            b = segments[j]
            if a.view.camera == b.view.camera:
                continue
            cosine = float(np.clip(a.vector @ b.vector, -1.0, 1.0))
            for name, opts in variant_opts.items():
                detail = score(graph, a.view, b.view, cosine, **opts)
                if detail["score"] is not None:
                    matrices[name][i, j] = matrices[name][j, i] = detail["score"]

    # Ground-truth cross-camera pairs among labeled tracks.
    gt_pairs = set()
    labeled = [i for i, t in enumerate(tracks) if t["gt_pid"] is not None]
    for i, j in combinations(labeled, 2):
        if (
            tracks[i]["camera"] != tracks[j]["camera"]
            and tracks[i]["gt_pid"] == tracks[j]["gt_pid"]
        ):
            gt_pairs.add((i, j))

    # Ground-truth adjacent transitions (ordered by start time per PID).
    gt_by_pid: dict[int, list[int]] = defaultdict(list)
    for i in labeled:
        gt_by_pid[tracks[i]["gt_pid"]].append(i)
    gt_transitions = set()
    for _pid, idxs in gt_by_pid.items():
        idxs_sorted = sorted(
            idxs, key=lambda idx: (tracks[idx]["start_us"], tracks[idx]["camera"])
        )
        for a, b in zip(idxs_sorted, idxs_sorted[1:], strict=False):
            if tracks[a]["camera"] != tracks[b]["camera"]:
                gt_transitions.add((min(a, b), max(a, b)))

    out = {}
    for name, mat in matrices.items():
        members, _ = resolve(
            graph if name != "appearance" else None,
            segments,
            mat,
            strict=(name == "combined"),
        )
        pred_pairs = set()
        for i, j in combinations(labeled, 2):
            if (
                tracks[i]["camera"] != tracks[j]["camera"]
                and members[tracks[i]["key"]] == members[tracks[j]["key"]]
            ):
                pred_pairs.add((i, j))
        tp = len(pred_pairs & gt_pairs)
        fp = len(pred_pairs - gt_pairs)  # false merges
        fn = len(gt_pairs - pred_pairs)  # false splits
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0

        # Transition / journey correctness among predicted groups.
        wrong_transitions = 0
        correct_transitions = 0
        pred_groups: dict[str, list[int]] = defaultdict(list)
        for i in labeled:
            pred_groups[members[tracks[i]["key"]]].append(i)
        for g_idxs in pred_groups.values():
            if len(g_idxs) < 2:
                continue
            g_sorted = sorted(
                g_idxs, key=lambda idx: (tracks[idx]["start_us"], tracks[idx]["camera"])
            )
            for a, b in zip(g_sorted, g_sorted[1:], strict=False):
                if tracks[a]["camera"] == tracks[b]["camera"]:
                    continue
                if tracks[a]["gt_pid"] == tracks[b]["gt_pid"]:
                    correct_transitions += 1
                else:
                    wrong_transitions += 1

        out[name] = {
            "predicted_cross_cam_pairs": len(pred_pairs),
            "ground_truth_cross_cam_pairs": len(gt_pairs),
            "true_positives": tp,
            "false_merges_fp": fp,
            "false_splits_fn": fn,
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "correct_transitions": correct_transitions,
            "wrong_transitions": wrong_transitions,
            "transition_accuracy": (
                correct_transitions / (correct_transitions + wrong_transitions)
                if (correct_transitions + wrong_transitions)
                else None
            ),
            "predicted_groups_total": len(set(members.values())),
        }
    return out


def benchmark_search_latency(
    vectors: np.ndarray, tracks: list[dict], version: str, repeats: int = 3
) -> dict:
    keys = [t["key"] for t in tracks]
    cams = [t["camera"] for t in tracks]
    index = AppearanceIndex(keys, cams, vectors, version)
    # Use a deterministic sample of up to 100 queries.
    step = max(1, len(tracks) // 100)
    sample = list(range(0, len(tracks), step))[:100]
    times_ms = []
    for _ in range(repeats):
        for i in sample:
            t0 = time.perf_counter()
            index.search(vectors[i], cams[i], version, k=10)
            times_ms.append((time.perf_counter() - t0) * 1000.0)
    arr = np.asarray(times_ms, dtype=np.float64)
    return {
        "queries_timed": len(times_ms),
        "median_ms": round(float(np.median(arr)), 4),
        "mean_ms": round(float(arr.mean()), 4),
        "p95_ms": round(float(np.percentile(arr, 95)), 4),
        "p99_ms": round(float(np.percentile(arr, 99)), 4),
    }


def paired_bootstrap_by_pid(
    ctrl_details: list[dict],
    cand_details: list[dict],
    *,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict:
    """Cluster bootstrap over identities for paired (candidate - control) CIs."""
    ctrl_map = {d["track_key"]: d for d in ctrl_details}
    cand_map = {d["track_key"]: d for d in cand_details}
    shared = sorted(set(ctrl_map) & set(cand_map))
    if not shared:
        return {}
    by_pid: dict[int, list[tuple[float, float, float, float]]] = defaultdict(list)
    wins = ties = losses = 0
    pid_r1_ctrl = defaultdict(list)
    pid_r1_cand = defaultdict(list)
    for k in shared:
        c, e = ctrl_map[k], cand_map[k]
        pid = c["pid"]
        by_pid[pid].append(
            (float(c["r1"]), float(e["r1"]), float(c["ap"]), float(e["ap"]))
        )
        pid_r1_ctrl[pid].append(float(c["r1"]))
        pid_r1_cand[pid].append(float(e["r1"]))
    for pid in by_pid:
        dc = float(np.mean(pid_r1_ctrl[pid]))
        de = float(np.mean(pid_r1_cand[pid]))
        if de > dc + 1e-12:
            wins += 1
        elif de < dc - 1e-12:
            losses += 1
        else:
            ties += 1

    pids = sorted(by_pid)
    # Precompute per-PID sums and counts for fast vectorized bootstrap.
    pid_stats = np.array(
        [
            [
                len(by_pid[p]),
                sum(x[0] for x in by_pid[p]),
                sum(x[1] for x in by_pid[p]),
                sum(x[2] for x in by_pid[p]),
                sum(x[3] for x in by_pid[p]),
            ]
            for p in pids
        ],
        dtype=np.float64,
    )
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(pids), size=(n_boot, len(pids)))
    sampled = pid_stats[idx].sum(axis=1)  # (n_boot, 5)
    dr1 = (sampled[:, 2] - sampled[:, 1]) / sampled[:, 0]
    dmap = (sampled[:, 4] - sampled[:, 3]) / sampled[:, 0]
    return {
        "identities": len(pids),
        "paired_queries": len(shared),
        "bootstrap_samples": n_boot,
        "rank_1_delta": {
            "mean": float(dr1.mean()),
            "ci95_low": float(np.percentile(dr1, 2.5)),
            "ci95_high": float(np.percentile(dr1, 97.5)),
            "p_cand_better": float(np.mean(dr1 > 0)),
        },
        "mAP_delta": {
            "mean": float(dmap.mean()),
            "ci95_low": float(np.percentile(dmap, 2.5)),
            "ci95_high": float(np.percentile(dmap, 97.5)),
            "p_cand_better": float(np.mean(dmap > 0)),
        },
        "per_identity_rank1": {"wins": wins, "ties": ties, "losses": losses},
    }


def strip_private(result: dict) -> dict:
    return {k: v for k, v in result.items() if not k.startswith("_")}


def write_comparison_csv(path: Path, report: dict) -> None:
    ctrl = report["control"]["pools"]["all_labeled"]
    cand = report["candidate"]["pools"]["all_labeled"]
    cp = report["control"]["performance"]
    kp = report["candidate"]["performance"]
    cs = report["control"]["search_latency"]
    ks = report["candidate"]["search_latency"]
    rows = [
        ("Rank-1", ctrl["rank_1"], cand["rank_1"]),
        ("Rank-5", ctrl["rank_5"], cand["rank_5"]),
        ("Rank-10", ctrl["rank_10"], cand["rank_10"]),
        ("mAP", ctrl["mAP"], cand["mAP"]),
        (
            "Precision",
            ctrl["operating_point"]["precision"],
            cand["operating_point"]["precision"],
        ),
        (
            "Recall",
            ctrl["operating_point"]["recall"],
            cand["operating_point"]["recall"],
        ),
        ("F1", ctrl["operating_point"]["f1"], cand["operating_point"]["f1"]),
        (
            "False accept rate (absent)",
            ctrl["operating_point"]["absent_false_accept_rate"],
            cand["operating_point"]["absent_false_accept_rate"],
        ),
        (
            "Wrong accept rate (queries)",
            ctrl["operating_point"]["wrong_accept_rate_on_queries"],
            cand["operating_point"]["wrong_accept_rate_on_queries"],
        ),
        (
            "False rejection rate",
            ctrl["operating_point"]["false_rejection_rate"],
            cand["operating_point"]["false_rejection_rate"],
        ),
        (
            "ROC-AUC (cosine)",
            report["control"]["similarity"]["roc_auc"],
            report["candidate"]["similarity"]["roc_auc"],
        ),
        (
            "Cohen d (sep)",
            report["control"]["similarity"]["cohens_d"],
            report["candidate"]["similarity"]["cohens_d"],
        ),
        (
            "Assoc F1 (appearance)",
            report["control"]["association"]["appearance"]["f1"],
            report["candidate"]["association"]["appearance"]["f1"],
        ),
        (
            "Assoc F1 (combined topo)",
            report["control"]["association"]["combined"]["f1"],
            report["candidate"]["association"]["combined"]["f1"],
        ),
        ("Model load time (s)", cp["load_seconds"], kp["load_seconds"]),
        ("Inference ms/crop", cp["avg_ms_per_crop"], kp["avg_ms_per_crop"]),
        ("Embeddings/s", cp["embeddings_per_second"], kp["embeddings_per_second"]),
        ("Search median ms", cs["median_ms"], ks["median_ms"]),
        ("Search p95 ms", cs["p95_ms"], ks["p95_ms"]),
        ("Peak RAM (MiB)", cp["peak_rss_mib"], kp["peak_rss_mib"]),
        (
            "PGVector raw bytes/track",
            cp["pgvector_raw_bytes_per_track"],
            kp["pgvector_raw_bytes_per_track"],
        ),
    ]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["metric", "frozen", "epoch5", "difference"])
        for label, a, b in rows:
            diff = None if a is None or b is None else b - a
            writer.writerow([label, a, b, diff])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/experiments/clipreid_epoch5_pilot.yaml"),
    )
    parser.add_argument(
        "--scope",
        required=True,
        choices=["pilot_2cam", "expansion_8cam"],
    )
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    output_dir = Path(cfg["output_dir"])
    fixture = json.loads(
        (output_dir / "fixtures" / f"{args.scope}.json").read_text(encoding="utf-8")
    )
    tracks = fixture["tracks"]
    cameras = sorted(fixture["scope"]["cameras"])
    graph = load_graph(Path(cfg["sources"]["topology_graph"]), cameras)
    excluded_review = set(cfg["ground_truth"].get("excluded_review_pids", []))

    # Existing production association defaults converted to cosine scale:
    # app.topology.scoring uses base = (cosine + 1) / 2.
    cos_thr = 2.0 * MIN_SCORE - 1.0  # 0.70
    cos_margin = 2.0 * MARGIN  # 0.02

    # Stratification pools for transparent leakage & overfitting reporting.
    all_idx = list(range(len(tracks)))
    pools_def = {
        "all_labeled": all_idx,
        "validation_split_only": [
            i
            for i, t in enumerate(tracks)
            if t["split_tag"] in ("validation", "unlabeled")
        ],
        "unseen_non_split_only": [
            i
            for i, t in enumerate(tracks)
            if t["split_tag"] in ("unseen_non_split", "unlabeled")
        ],
        "sensitivity_no_flagged": [
            i for i, t in enumerate(tracks) if t["gt_pid"] not in excluded_review
        ],
    }

    report: dict = {
        "schema": "epoch5-phase4-evaluation-v1",
        "scope": fixture["scope"],
        "fixture_summary": fixture["summary"],
        "crops_manifest_sha256": fixture["crops_manifest_sha256"],
        "topology_graph_id": fixture["topology_graph_id"],
        "production_operating_point": {
            "association_min_score": MIN_SCORE,
            "association_margin": MARGIN,
            "equivalent_cosine_threshold": cos_thr,
            "equivalent_cosine_margin": cos_margin,
        },
        "unavailable_metrics": {
            "single_camera_idf1_idsw_delta": (
                "Detection and ByteTrack outputs are intentionally held identical "
                "across both encoders to isolate appearance-encoder effects."
            ),
            "gpu_utilization_and_vram": (
                "CPU-only host (Intel Iris Xe; CUDA unavailable)."
            ),
            "live_postgres_index_storage": (
                "Docker daemon stopped on host; pgvector raw byte estimate "
                "(1280*4+8=5128 B/track) is reported alongside NPZ artifact size."
            ),
            "text_only_and_combined_rrf_accuracy": (
                "Semantic text-query path is unchanged (512-d CLIP) and verified "
                "via unit/integration regression tests rather than MOT person-ID "
                "labels."
            ),
        },
    }

    raw_details = {}
    for role in ("control", "candidate"):
        emb_path = output_dir / "embeddings" / args.scope / f"{role}.npz"
        perf_path = output_dir / "embeddings" / args.scope / f"{role}_perf.json"
        with np.load(emb_path, allow_pickle=False) as data:
            keys = data["track_keys"].tolist()
            vecs = unit(data["track_vectors"])
            meta = json.loads(str(data["metadata"].item()))
        if keys != [t["key"] for t in tracks]:
            raise ValueError(f"Track key mismatch in {emb_path}")
        perf = json.loads(perf_path.read_text(encoding="utf-8"))
        pool_results = {}
        raw_details[role] = {}
        for pname, pidx in pools_def.items():
            res = evaluate_retrieval_pool(
                vecs, tracks, pidx, cos_threshold=cos_thr, cos_margin=cos_margin
            )
            raw_details[role][pname] = res.get("_query_details", [])
            pool_results[pname] = strip_private(res)

        report[role] = {
            "model_id": meta["model_id"],
            "preprocessing": meta["preprocessing"],
            "performance": perf,
            "search_latency": benchmark_search_latency(vecs, tracks, meta["model_id"]),
            "similarity": pair_distribution(vecs, tracks),
            "pools": pool_results,
            "association": evaluate_association(vecs, tracks, graph, meta["model_id"]),
        }

    # Verify zero cross-model contamination and equal coverage.
    if report["control"]["model_id"] == report["candidate"]["model_id"]:
        raise RuntimeError("Control and candidate model IDs are identical!")

    # Paired bootstrap confidence intervals by identity on each pool.
    report["paired_uncertainty"] = {
        pname: paired_bootstrap_by_pid(
            raw_details["control"][pname], raw_details["candidate"][pname]
        )
        for pname in pools_def
    }

    # Failure-case audit on all_labeled.
    ctrl_by_k = {d["track_key"]: d for d in raw_details["control"]["all_labeled"]}
    cand_by_k = {d["track_key"]: d for d in raw_details["candidate"]["all_labeled"]}
    fixed = sorted(
        k for k in ctrl_by_k if not ctrl_by_k[k]["r1"] and cand_by_k[k]["r1"]
    )
    regressed = sorted(
        k for k in ctrl_by_k if ctrl_by_k[k]["r1"] and not cand_by_k[k]["r1"]
    )
    both_wrong = sorted(
        k for k in ctrl_by_k if not ctrl_by_k[k]["r1"] and not cand_by_k[k]["r1"]
    )
    report["rank1_transitions"] = {
        "both_correct": sum(
            1 for k in ctrl_by_k if ctrl_by_k[k]["r1"] and cand_by_k[k]["r1"]
        ),
        "fixed_by_epoch5": len(fixed),
        "regressed_by_epoch5": len(regressed),
        "both_wrong": len(both_wrong),
        "fixed_keys_sample": fixed[:20],
        "regressed_keys_sample": regressed[:20],
        "both_wrong_keys_sample": both_wrong[:20],
    }

    res_dir = output_dir / "results" / args.scope
    res_dir.mkdir(parents=True, exist_ok=True)
    json_path = res_dir / "metrics.json"
    csv_path = res_dir / "comparison.csv"
    json_path.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_comparison_csv(csv_path, report)
    print(f"Wrote {json_path} and {csv_path}")
    print(
        "Summary (all_labeled):",
        json.dumps(
            {
                "frozen_r1": round(
                    report["control"]["pools"]["all_labeled"]["rank_1"], 4
                ),
                "epoch5_r1": round(
                    report["candidate"]["pools"]["all_labeled"]["rank_1"], 4
                ),
                "frozen_mAP": round(
                    report["control"]["pools"]["all_labeled"]["mAP"], 4
                ),
                "epoch5_mAP": round(
                    report["candidate"]["pools"]["all_labeled"]["mAP"], 4
                ),
                "fixed": len(fixed),
                "regressed": len(regressed),
                "both_wrong": len(both_wrong),
                "unseen_frozen_r1": round(
                    report["control"]["pools"]["unseen_non_split_only"].get(
                        "rank_1", 0.0
                    ),
                    4,
                ),
                "unseen_epoch5_r1": round(
                    report["candidate"]["pools"]["unseen_non_split_only"].get(
                        "rank_1", 0.0
                    ),
                    4,
                ),
            },
            indent=2,
        ),
    )


if __name__ == "__main__":
    main()
