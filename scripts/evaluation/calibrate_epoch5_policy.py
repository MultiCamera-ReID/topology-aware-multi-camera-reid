"""Fast, exact Phase 5A threshold calibration and false-match reduction.

Reuses cached Phase 4 embeddings (read-only) and precomputes pair score
matrices and per-query rankings once so all sweeps, margin/ambiguity ablations,
5-fold identity-grouped CV, journey continuation, and three-tier confidence
checks run in ~1 minute.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import time
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
from app.association.resolve import MARGIN, MIN_SCORE, Segment, link_barrier, resolve
from app.reid.search import unit
from app.topology.scoring import View, score


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_graph(path: Path, cameras: list[int]) -> nx.DiGraph:
    raw = json.loads(path.read_text(encoding="utf-8"))
    graph = nx.DiGraph()
    graph.graph.update(dict(raw.get("graph", {})))
    cam_set = set(cameras)
    for node in raw.get("nodes", []):
        if node["id"] in cam_set:
            graph.add_node(node["id"], **{k: v for k, v in node.items() if k != "id"})
    for edge in raw.get("edges", []):
        if edge["source"] in cam_set and edge["target"] in cam_set:
            attrs = {k: v for k, v in edge.items() if k not in ("source", "target")}
            graph.add_edge(edge["source"], edge["target"], **attrs)
    return graph


def fbeta(precision: float, recall: float, beta: float = 0.5) -> float:
    b2 = beta * beta
    denom = b2 * precision + recall
    return (1.0 + b2) * precision * recall / denom if denom > 0 else 0.0


def roc_auc_exact(pos: np.ndarray, neg: np.ndarray) -> float | None:
    if len(pos) == 0 or len(neg) == 0:
        return None
    all_s = np.concatenate([pos, neg])
    order = np.argsort(all_s, kind="mergesort")
    ranks = np.empty(len(all_s), dtype=np.float64)
    n = len(all_s)
    i = 0
    while i < n:
        j = i + 1
        while j < n and all_s[order[j]] == all_s[order[i]]:
            j += 1
        ranks[order[i:j]] = 0.5 * (i + j - 1) + 1.0
        i = j
    np_ = float(len(pos))
    nn_ = float(len(neg))
    return float((ranks[: len(pos)].sum() - np_ * (np_ + 1.0) / 2.0) / (np_ * nn_))


def pr_auc_trapz(pos: np.ndarray, neg: np.ndarray, grid: np.ndarray) -> float | None:
    if len(pos) == 0 or len(neg) == 0:
        return None
    tp = np.array([(pos >= t).sum() for t in grid], dtype=np.float64)
    fp = np.array([(neg >= t).sum() for t in grid], dtype=np.float64)
    prec = np.divide(tp, tp + fp, out=np.ones_like(tp), where=(tp + fp) > 0)
    rec = tp / float(len(pos))
    order = np.argsort(rec)
    return float(np.trapz(prec[order], rec[order]))


def build_score_matrices(
    vectors: np.ndarray, tracks: list[dict], graph: nx.DiGraph
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    n = len(tracks)
    cos_mat = np.clip(vectors @ vectors.T, -1.0, 1.0).astype(np.float32)
    cams = np.array([int(t["camera"]) for t in tracks], dtype=np.int32)
    same_cam = cams[:, None] == cams[None, :]
    cos_mat[same_cam] = -np.inf

    app_mat = np.full((n, n), -np.inf, dtype=np.float32)
    topo_mat = np.full((n, n), -np.inf, dtype=np.float32)
    views = [View(t["camera"], t["start_us"] / 1e6, t["end_us"] / 1e6) for t in tracks]
    for i in range(n):
        for j in range(i + 1, n):
            if same_cam[i, j]:
                continue
            c = float(cos_mat[i, j])
            base = (c + 1.0) / 2.0
            app_mat[i, j] = app_mat[j, i] = base
            d = score(
                graph,
                views[i],
                views[j],
                c,
                generic=True,
                adjacency=True,
                timing=True,
            )
            if d["score"] is not None:
                topo_mat[i, j] = topo_mat[j, i] = float(d["score"])
    return cos_mat, app_mat, topo_mat, cams


def precompute_query_stats(
    cos_mat: np.ndarray, tracks: list[dict], indices: list[int], cams: np.ndarray
) -> dict:
    """Precompute top-1, standard gap, identity-aware gap, and mutual check once."""
    n_idx = len(indices)
    top1 = np.empty(n_idx, dtype=np.float64)
    gap_std = np.empty(n_idx, dtype=np.float64)
    gap_ida = np.empty(n_idx, dtype=np.float64)
    r1_ok = np.zeros(n_idx, dtype=bool)
    mutual = np.zeros(n_idx, dtype=bool)
    pids = np.array([int(tracks[i]["gt_pid"]) for i in indices], dtype=np.int64)

    # Precompute reverse best index per (track, camera).
    cam_lists = {int(c): np.flatnonzero(cams == c) for c in np.unique(cams)}
    rev_best = {}
    for k, qi in enumerate(indices):
        row = cos_mat[qi]
        order = np.argsort(-row, kind="stable")
        valid = [int(j) for j in order if np.isfinite(row[j])]
        best_j = valid[0]
        best_s = float(row[best_j])
        top_pid = tracks[best_j]["gt_pid"]
        second_std = float(row[valid[1]]) if len(valid) > 1 else -1.0
        second_ida = -1.0
        for cj in valid[1:]:
            if top_pid is not None and tracks[cj]["gt_pid"] == top_pid:
                continue
            second_ida = float(row[cj])
            break
        qcam = int(cams[qi])
        key = (best_j, qcam)
        if key not in rev_best:
            ix = cam_lists[qcam]
            rb = int(ix[np.argmax(cos_mat[best_j, ix])])
            rev_best[key] = rb
        top1[k] = best_s
        gap_std[k] = best_s - second_std
        gap_ida[k] = best_s - second_ida
        r1_ok[k] = top_pid is not None and top_pid == tracks[qi]["gt_pid"]
        mutual[k] = rev_best[key] == qi
    return {
        "top1": top1,
        "gap_std": gap_std,
        "gap_ida": gap_ida,
        "r1_ok": r1_ok,
        "mutual": mutual,
        "pids": pids,
    }


def eval_query_fast(
    qs: dict,
    abs_s: dict,
    *,
    cos_threshold: float,
    cos_margin: float,
    identity_aware: bool = False,
    require_mutual: bool = False,
) -> dict:
    qgap = qs["gap_ida"] if identity_aware else qs["gap_std"]
    agap = abs_s["gap_ida"] if identity_aware else abs_s["gap_std"]
    q_acc = (qs["top1"] >= cos_threshold) & (qgap >= cos_margin)
    a_acc = (abs_s["top1"] >= cos_threshold) & (agap >= cos_margin)
    if require_mutual:
        q_acc = q_acc & qs["mutual"]
        a_acc = a_acc & abs_s["mutual"]
    tp = int((q_acc & qs["r1_ok"]).sum())
    fp_wrong = int((q_acc & ~qs["r1_ok"]).sum())
    nq = len(qs["top1"])
    fn = nq - tp - fp_wrong
    na = len(abs_s["top1"])
    abs_fp = int(a_acc.sum())
    abs_tn = na - abs_fp
    total_fp = fp_wrong + abs_fp
    prec = tp / (tp + total_fp) if (tp + total_fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    cov = (tp + fp_wrong + abs_fp) / (nq + na) if (nq + na) else 0.0
    return {
        "cosine_threshold": round(cos_threshold, 4),
        "cosine_margin": round(cos_margin, 4),
        "queries": nq,
        "absent_queries": na,
        "tp": tp,
        "fp_wrong_identity": fp_wrong,
        "fp_absent_person": abs_fp,
        "fn": fn,
        "tn_absent_rejected": abs_tn,
        "precision": prec,
        "recall": rec,
        "f1": fbeta(prec, rec, 1.0),
        "f05": fbeta(prec, rec, 0.5),
        "tpr": rec,
        "wrong_accept_rate": fp_wrong / nq if nq else 0.0,
        "absent_far": abs_fp / na if na else 0.0,
        "absent_rejection_rate": abs_tn / na if na else 0.0,
        "frr": fn / nq if nq else 0.0,
        "auto_coverage": cov,
        "correct_id_rate_r1": float(qs["r1_ok"].mean()) if nq else 0.0,
    }


def eval_association_point(
    tracks: list[dict],
    segments: list[Segment],
    graph: nx.DiGraph | None,
    matrix: np.ndarray,
    gt_pairs: set[tuple[int, int]],
    labeled_idx: list[int],
    labeled_cross_pairs: list[tuple[int, int]],
    multi_pids: list[int],
    pid_to_indices: dict[int, list[int]],
    *,
    min_score: float,
    margin: float,
    strict: bool,
) -> dict:
    members, _ = resolve(
        graph, segments, matrix, strict=strict, min_score=min_score, margin=margin
    )
    pred_pairs = {
        (i, j)
        for i, j in labeled_cross_pairs
        if members[tracks[i]["key"]] == members[tracks[j]["key"]]
    }
    tp = len(pred_pairs & gt_pairs)
    fp = len(pred_pairs - gt_pairs)
    fn = len(gt_pairs - pred_pairs)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    frag = (
        float(
            np.mean(
                [
                    len({members[tracks[i]["key"]] for i in pid_to_indices[p]})
                    for p in multi_pids
                ]
            )
        )
        if multi_pids
        else 0.0
    )
    pred_groups: dict[str, list[int]] = defaultdict(list)
    for i in labeled_idx:
        pred_groups[members[tracks[i]["key"]]].append(i)
    correct_tr = wrong_tr = 0
    for idxs in pred_groups.values():
        if len(idxs) < 2:
            continue
        ordered = sorted(
            idxs, key=lambda idx: (tracks[idx]["start_us"], tracks[idx]["camera"])
        )
        for a, b in zip(ordered, ordered[1:], strict=False):
            if tracks[a]["camera"] == tracks[b]["camera"]:
                continue
            if tracks[a]["gt_pid"] == tracks[b]["gt_pid"]:
                correct_tr += 1
            else:
                wrong_tr += 1
    return {
        "score_threshold": round(min_score, 4),
        "cosine_threshold": round(2.0 * min_score - 1.0, 4),
        "score_margin": round(margin, 4),
        "cosine_margin": round(2.0 * margin, 4),
        "tp": tp,
        "false_merges_fp": fp,
        "fn": fn,
        "precision": prec,
        "recall": rec,
        "f1": fbeta(prec, rec, 1.0),
        "f05": fbeta(prec, rec, 0.5),
        "fragmentation_clusters_per_pid": frag,
        "correct_transitions": correct_tr,
        "wrong_transitions": wrong_tr,
        "transition_precision": (
            correct_tr / (correct_tr + wrong_tr) if (correct_tr + wrong_tr) else 0.0
        ),
    }


def eval_journey_continuation(
    topo_mat: np.ndarray,
    tracks: list[dict],
    q_indices: list[int],
    *,
    score_threshold: float,
    score_margin: float,
) -> dict:
    accepted_ok = accepted_bad = rejected = 0
    for qi in q_indices:
        t = tracks[qi]
        cands = [
            j
            for j in range(len(tracks))
            if tracks[j]["camera"] != t["camera"]
            and tracks[j]["start_us"] >= t["start_us"]
            and np.isfinite(topo_mat[qi, j])
        ]
        if not cands:
            rejected += 1
            continue
        cands.sort(key=lambda j: (-topo_mat[qi, j], tracks[j]["key"]))
        best_j = cands[0]
        best_s = float(topo_mat[qi, best_j])
        second_s = float(topo_mat[qi, cands[1]]) if len(cands) > 1 else -1.0
        if best_s >= score_threshold and (best_s - second_s) >= score_margin:
            if tracks[best_j]["gt_pid"] == t["gt_pid"]:
                accepted_ok += 1
            else:
                accepted_bad += 1
        else:
            rejected += 1
    total_acc = accepted_ok + accepted_bad
    total = total_acc + rejected
    return {
        "accepted_correct": accepted_ok,
        "accepted_wrong": accepted_bad,
        "rejected_or_review": rejected,
        "precision": accepted_ok / total_acc if total_acc else 0.0,
        "coverage": total_acc / total if total else 0.0,
        "wrong_accept_rate": accepted_bad / total if total else 0.0,
    }


def eval_three_tier(
    qs: dict, abs_s: dict, *, high_cos: float, high_margin: float, med_cos: float
) -> dict:
    qh = (qs["top1"] >= high_cos) & (qs["gap_std"] >= high_margin)
    qm = (~qh) & (qs["top1"] >= med_cos)
    ql = (~qh) & (~qm)
    ah = (abs_s["top1"] >= high_cos) & (abs_s["gap_std"] >= high_margin)
    am = (~ah) & (abs_s["top1"] >= med_cos)
    al = (~ah) & (~am)
    counts = {
        "high_correct": int((qh & qs["r1_ok"]).sum()),
        "high_wrong": int((qh & ~qs["r1_ok"]).sum()),
        "high_absent": int(ah.sum()),
        "medium_correct": int((qm & qs["r1_ok"]).sum()),
        "medium_wrong": int((qm & ~qs["r1_ok"]).sum()),
        "medium_absent": int(am.sum()),
        "low_correct": int((ql & qs["r1_ok"]).sum()),
        "low_wrong": int((ql & ~qs["r1_ok"]).sum()),
        "low_absent": int(al.sum()),
    }
    nq, na = len(qs["top1"]), len(abs_s["top1"])
    total = nq + na
    high_n = counts["high_correct"] + counts["high_wrong"] + counts["high_absent"]
    med_n = counts["medium_correct"] + counts["medium_wrong"] + counts["medium_absent"]
    low_n = counts["low_correct"] + counts["low_wrong"] + counts["low_absent"]
    return {
        "tiers": {
            "high_cos": high_cos,
            "high_margin": high_margin,
            "medium_cos": med_cos,
        },
        "counts": counts,
        "high_fraction": high_n / total if total else 0.0,
        "medium_review_fraction": med_n / total if total else 0.0,
        "low_fraction": low_n / total if total else 0.0,
        "high_precision": counts["high_correct"] / high_n if high_n else 0.0,
        "medium_precision": counts["medium_correct"] / med_n if med_n else 0.0,
        "high_recall_of_genuine": counts["high_correct"] / nq if nq else 0.0,
        "high_or_medium_recall_of_genuine": (
            (counts["high_correct"] + counts["medium_correct"]) / nq if nq else 0.0
        ),
        "high_absent_far": counts["high_absent"] / na if na else 0.0,
        "high_wrong_rate": counts["high_wrong"] / nq if nq else 0.0,
    }


def run_grouped_cv(
    qs: dict,
    *,
    cos_grid: list[float],
    margin_grid: list[float],
    max_wrong_accept: float,
    k: int = 5,
    seed: int = 42,
) -> dict:
    pids = sorted({int(p) for p in qs["pids"]})
    rng = np.random.default_rng(seed)
    rng.shuffle(pids)
    folds = [set(pids[i::k]) for i in range(k)]

    def score_mask(mask: np.ndarray, ct: float, cm: float) -> dict:
        acc = mask & (qs["top1"] >= ct) & (qs["gap_std"] >= cm)
        tp = int((acc & qs["r1_ok"]).sum())
        fp = int((acc & ~qs["r1_ok"]).sum())
        nq = int(mask.sum())
        fn = nq - tp - fp
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        return {
            "precision": prec,
            "recall": rec,
            "f05": fbeta(prec, rec, 0.5),
            "wrong_accept_rate": fp / nq if nq else 0.0,
        }

    fold_rows = []
    sel_cos, sel_mar = [], []
    for fi, vp in enumerate(folds):
        vm = np.isin(qs["pids"], list(vp))
        tm = ~vm
        best = None
        for ct in cos_grid:
            for cm in margin_grid:
                r = score_mask(tm, ct, cm)
                if r["wrong_accept_rate"] > max_wrong_accept:
                    continue
                cand = (r["f05"], r["recall"], -r["wrong_accept_rate"], ct, cm)
                if best is None or cand > best:
                    best = cand
        ct_s, cm_s = (
            (cos_grid[-1], margin_grid[-1]) if best is None else (best[3], best[4])
        )
        vr = score_mask(vm, ct_s, cm_s)
        sel_cos.append(ct_s)
        sel_mar.append(cm_s)
        fold_rows.append(
            {
                "fold": fi,
                "train_queries": int(tm.sum()),
                "val_queries": int(vm.sum()),
                "val_pids": len(vp),
                "selected_cos": ct_s,
                "selected_margin": cm_s,
                "val_precision": vr["precision"],
                "val_recall": vr["recall"],
                "val_f05": vr["f05"],
                "val_wrong_accept_rate": vr["wrong_accept_rate"],
            }
        )
    return {
        "folds": k,
        "max_wrong_accept_constraint": max_wrong_accept,
        "median_selected_cos": float(np.median(sel_cos)),
        "median_selected_margin": float(np.median(sel_mar)),
        "mean_val_precision": float(np.mean([r["val_precision"] for r in fold_rows])),
        "mean_val_recall": float(np.mean([r["val_recall"] for r in fold_rows])),
        "mean_val_f05": float(np.mean([r["val_f05"] for r in fold_rows])),
        "mean_val_wrong_accept_rate": float(
            np.mean([r["val_wrong_accept_rate"] for r in fold_rows])
        ),
        "per_fold": fold_rows,
    }


def save_plots(
    plots_dir: Path,
    q_sweep: dict[str, list[dict]],
    assoc_sweep: dict[str, list[dict]],
    pair_curves: dict[str, dict],
    prod_cos: float,
    cal_cos: float,
) -> None:
    plots_dir.mkdir(parents=True, exist_ok=True)
    colors = {"frozen": "#4b5563", "epoch5": "#0d9488"}

    # 1. Coverage vs Precision
    fig, ax = plt.subplots(figsize=(6.8, 4.5))
    for label in ("frozen", "epoch5"):
        rows = sorted(q_sweep[label], key=lambda r: r["auto_coverage"])
        ax.plot(
            [r["auto_coverage"] for r in rows],
            [r["precision"] for r in rows],
            marker="o",
            markersize=3,
            linewidth=2,
            color=colors[label],
            label=label,
        )
    ax.set_xlabel("Automatic match coverage (fraction accepted)")
    ax.set_ylabel("Query acceptance precision")
    ax.set_title("Coverage vs Precision (Query-Level, Δcos=0.02)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(plots_dir / "coverage_vs_precision.png", dpi=150)
    plt.close(fig)

    # 2. False Acceptance vs Threshold
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2), sharey=True)
    for label in ("frozen", "epoch5"):
        rows = q_sweep[label]
        xs = [r["cosine_threshold"] for r in rows]
        axes[0].plot(
            xs,
            [r["wrong_accept_rate"] for r in rows],
            lw=2,
            color=colors[label],
            label=label,
        )
        axes[1].plot(
            xs, [r["absent_far"] for r in rows], lw=2, color=colors[label], label=label
        )
    for ax in axes:
        ax.axvline(prod_cos, color="#dc2626", ls="--", label=f"Prod ({prod_cos})")
        ax.axvline(cal_cos, color="#059669", ls=":", label=f"Cal ({cal_cos})")
        ax.set_xlabel("Cosine threshold")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)
    axes[0].set_title("Query Wrong-Accept Rate vs Threshold")
    axes[0].set_ylabel("False acceptance rate")
    axes[1].set_title("Absent-Person FAR (n=17) vs Threshold")
    fig.tight_layout()
    fig.savefig(plots_dir / "false_acceptance_vs_threshold.png", dpi=150)
    plt.close(fig)

    # 3. False Merges & F0.5 vs Threshold
    fig, axes = plt.subplots(1, 2, figsize=(10.8, 4.2))
    for label in ("frozen", "epoch5"):
        rows = assoc_sweep[label]
        xs = [r["cosine_threshold"] for r in rows]
        axes[0].plot(
            xs,
            [r["app_false_merges"] for r in rows],
            lw=2,
            color=colors[label],
            label=f"{label} (app)",
        )
        axes[0].plot(
            xs,
            [r["topo_false_merges"] for r in rows],
            lw=1.7,
            ls="--",
            color=colors[label],
            label=f"{label} (topo)",
        )
        axes[1].plot(
            xs,
            [r["app_f05"] for r in rows],
            lw=2,
            color=colors[label],
            label=f"{label} (app)",
        )
        axes[1].plot(
            xs,
            [r["topo_f05"] for r in rows],
            lw=1.7,
            ls="--",
            color=colors[label],
            label=f"{label} (topo)",
        )
    for ax in axes:
        ax.axvline(prod_cos, color="#dc2626", ls="--", lw=1.0)
        ax.axvline(cal_cos, color="#059669", ls=":", lw=1.2)
        ax.set_xlabel("Equivalent cosine threshold")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=7.5)
    axes[0].set_title("False Merges vs Threshold (8 cameras)")
    axes[0].set_ylabel("False merges (impostor pairs)")
    axes[1].set_title("Association F0.5 vs Threshold (8 cameras)")
    axes[1].set_ylabel("F0.5 score")
    fig.tight_layout()
    fig.savefig(plots_dir / "association_false_merges_f05.png", dpi=150)
    plt.close(fig)

    # 4. Pairwise ROC & PR curves
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
    for label in ("frozen", "epoch5"):
        c = pair_curves[label]
        axes[0].plot(
            c["fpr"],
            c["tpr"],
            lw=2,
            color=colors[label],
            label=f"{label} (AUC={c['roc_auc']:.4f})",
        )
        axes[1].plot(
            c["recall"],
            c["precision"],
            lw=2,
            color=colors[label],
            label=f"{label} (AP={c['pr_auc']:.4f})",
        )
    axes[0].plot([0, 1], [0, 1], "k:", lw=1)
    axes[0].set_title("Cross-Camera Pair ROC Curve (8 cameras)")
    axes[0].set_xlabel("Pairwise FAR")
    axes[0].set_ylabel("Pairwise TPR")
    axes[0].legend(fontsize=8.5)
    axes[0].grid(alpha=0.25)
    axes[1].set_title("Cross-Camera Pair PR Curve (8 cameras)")
    axes[1].set_xlabel("Pairwise Recall")
    axes[1].set_ylabel("Pairwise Precision")
    axes[1].legend(fontsize=8.5)
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(plots_dir / "roc_pr_curves.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase4-dir", type=Path, default=Path("artifacts/epoch5_phase4")
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("artifacts/epoch5_phase5a")
    )
    parser.add_argument(
        "--topology-graph",
        type=Path,
        default=Path(
            "artifacts/scout/topology/graph.json"
        ),
    )
    parser.add_argument("--scope", default="expansion_8cam")
    args = parser.parse_args()

    t_start = time.perf_counter()
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    fix_path = args.phase4_dir / "fixtures" / f"{args.scope}.json"
    fixture = json.loads(fix_path.read_text(encoding="utf-8"))
    tracks = fixture["tracks"]
    cameras = sorted(fixture["scope"]["cameras"])
    graph = load_graph(args.topology_graph, cameras)

    labeled_idx = [i for i, t in enumerate(tracks) if t["gt_pid"] is not None]
    cams_by_pid: dict[int, set[int]] = defaultdict(set)
    pid_to_indices: dict[int, list[int]] = defaultdict(list)
    for i in labeled_idx:
        pid = int(tracks[i]["gt_pid"])
        cams_by_pid[pid].add(int(tracks[i]["camera"]))
        pid_to_indices[pid].append(i)
    multi_pids = sorted(p for p, cs in cams_by_pid.items() if len(cs) >= 2)
    q_indices = [i for i in labeled_idx if len(cams_by_pid[tracks[i]["gt_pid"]]) >= 2]
    abs_indices = [i for i in labeled_idx if len(cams_by_pid[tracks[i]["gt_pid"]]) == 1]

    labeled_cross_pairs = [
        (i, j)
        for i, j in combinations(labeled_idx, 2)
        if tracks[i]["camera"] != tracks[j]["camera"]
    ]
    gt_pairs = {
        (i, j)
        for i, j in labeled_cross_pairs
        if tracks[i]["gt_pid"] == tracks[j]["gt_pid"]
    }

    data, model_ids, emb_hashes = {}, {}, {}
    for role, label in (("control", "frozen"), ("candidate", "epoch5")):
        p = args.phase4_dir / "embeddings" / args.scope / f"{role}.npz"
        emb_hashes[label] = sha256_file(p)
        with np.load(p, allow_pickle=False) as archive:
            if archive["track_keys"].tolist() != [t["key"] for t in tracks]:
                raise ValueError(f"Track key mismatch for {label}")
            data[label] = unit(archive["track_vectors"])
            model_ids[label] = json.loads(str(archive["metadata"].item()))["model_id"]

    cos_sweep = sorted(
        {
            round(float(x), 4)
            for x in list(np.linspace(0.60, 0.96, 19))
            + [
                0.70,
                0.78,
                0.80,
                0.82,
                0.84,
                0.85,
                0.86,
                0.87,
                0.88,
                0.89,
                0.895,
                0.90,
                0.905,
                0.91,
                0.92,
                0.93,
                0.94,
            ]
        }
    )
    assoc_cos_grid = [
        0.70,
        0.76,
        0.80,
        0.82,
        0.84,
        0.86,
        0.88,
        0.89,
        0.90,
        0.91,
        0.92,
        0.94,
    ]
    pair_grid = np.linspace(0.0, 0.99, 199)
    prod_cos = 2.0 * MIN_SCORE - 1.0  # 0.70
    prod_cos_margin = 2.0 * MARGIN  # 0.02

    q_sweep_by_model: dict[str, list[dict]] = {}
    assoc_sweep_by_model: dict[str, list[dict]] = {}
    pair_curves: dict[str, dict] = {}
    cv_results: dict[str, dict] = {}
    journey_results: dict[str, dict] = {}
    margin_ablation: dict[str, dict] = {}
    three_tier: dict[str, dict] = {}
    search_latency: dict[str, dict] = {}
    csv_rows = []

    for label in ("frozen", "epoch5"):
        t_m = time.perf_counter()
        vecs = data[label]
        cos_mat, app_mat, topo_mat, cams = build_score_matrices(vecs, tracks, graph)
        segments = [
            Segment(
                key=t["key"],
                run=label,
                encoder=model_ids[label],
                view=View(t["camera"], t["start_us"] / 1e6, t["end_us"] / 1e6),
                vector=vecs[i],
            )
            for i, t in enumerate(tracks)
        ]
        # Pre-filter link barriers once for speed (resolve(..., strict=True) stays exact).
        topo_strict = topo_mat.copy()
        for i in range(len(segments)):
            for j in np.flatnonzero(np.isfinite(topo_strict[i, i + 1 :])) + i + 1:
                if link_barrier(graph, segments[i].view, segments[j].view):
                    topo_strict[i, j] = topo_strict[j, i] = -np.inf
        print(
            f"[{label}] matrices ready in {time.perf_counter() - t_m:.1f}s", flush=True
        )

        # Pairwise ROC/PR.
        pos_arr = np.array([cos_mat[i, j] for i, j in gt_pairs], dtype=np.float64)
        neg_arr = np.array(
            [cos_mat[i, j] for i, j in labeled_cross_pairs if (i, j) not in gt_pairs],
            dtype=np.float64,
        )
        tpr = [(pos_arr >= t).mean() for t in pair_grid]
        fpr = [(neg_arr >= t).mean() for t in pair_grid]
        tp_p = np.array([(pos_arr >= t).sum() for t in pair_grid], dtype=np.float64)
        fp_p = np.array([(neg_arr >= t).sum() for t in pair_grid], dtype=np.float64)
        prec_p = np.divide(
            tp_p, tp_p + fp_p, out=np.ones_like(tp_p), where=(tp_p + fp_p) > 0
        )
        rec_p = tp_p / float(len(pos_arr))
        pair_curves[label] = {
            "tpr": tpr,
            "fpr": fpr,
            "precision": prec_p.tolist(),
            "recall": rec_p.tolist(),
            "roc_auc": roc_auc_exact(pos_arr, neg_arr),
            "pr_auc": pr_auc_trapz(pos_arr, neg_arr, pair_grid),
            "positive_pairs": len(pos_arr),
            "negative_pairs": len(neg_arr),
        }

        # Precompute query stats ONCE!
        qs = precompute_query_stats(cos_mat, tracks, q_indices, cams)
        abs_s = precompute_query_stats(cos_mat, tracks, abs_indices, cams)

        # Query-level sweep.
        q_rows = []
        for ct in cos_sweep:
            res = eval_query_fast(
                qs, abs_s, cos_threshold=ct, cos_margin=prod_cos_margin
            )
            q_rows.append(res)
            csv_rows.append({"model": label, "kind": "query", **res})
        q_sweep_by_model[label] = q_rows

        # Margin & ambiguity ablations (instant now!).
        ablation_rows = []
        for ct in (
            [0.70, 0.80, 0.84, 0.86, 0.88, 0.89, 0.90]
            if label == "epoch5"
            else [0.70, 0.84, 0.88, 0.90]
        ):
            for cm in [0.0, 0.02, 0.04, 0.06]:
                ablation_rows.append(
                    {
                        "cos": ct,
                        "margin": cm,
                        "standard": eval_query_fast(
                            qs, abs_s, cos_threshold=ct, cos_margin=cm
                        ),
                        "identity_aware_margin": eval_query_fast(
                            qs,
                            abs_s,
                            cos_threshold=ct,
                            cos_margin=cm,
                            identity_aware=True,
                        ),
                        "mutual_nearest": eval_query_fast(
                            qs,
                            abs_s,
                            cos_threshold=ct,
                            cos_margin=cm,
                            require_mutual=True,
                        ),
                    }
                )
        margin_ablation[label] = ablation_rows

        # Association sweeps using actual app.association.resolve!
        assoc_rows = []
        for ct in assoc_cos_grid:
            st = (ct + 1.0) / 2.0
            ar = eval_association_point(
                tracks,
                segments,
                None,
                app_mat,
                gt_pairs,
                labeled_idx,
                labeled_cross_pairs,
                multi_pids,
                pid_to_indices,
                min_score=st,
                margin=MARGIN,
                strict=False,
            )
            tr = eval_association_point(
                tracks,
                segments,
                graph,
                topo_strict,
                gt_pairs,
                labeled_idx,
                labeled_cross_pairs,
                multi_pids,
                pid_to_indices,
                min_score=st,
                margin=MARGIN,
                strict=True,
            )
            assoc_rows.append(
                {
                    "cosine_threshold": ct,
                    "score_threshold": round(st, 4),
                    "score_margin": MARGIN,
                    "app_tp": ar["tp"],
                    "app_false_merges": ar["false_merges_fp"],
                    "app_precision": ar["precision"],
                    "app_recall": ar["recall"],
                    "app_f1": ar["f1"],
                    "app_f05": ar["f05"],
                    "app_frag": ar["fragmentation_clusters_per_pid"],
                    "app_wrong_tr": ar["wrong_transitions"],
                    "topo_tp": tr["tp"],
                    "topo_false_merges": tr["false_merges_fp"],
                    "topo_precision": tr["precision"],
                    "topo_recall": tr["recall"],
                    "topo_f1": tr["f1"],
                    "topo_f05": tr["f05"],
                    "topo_frag": tr["fragmentation_clusters_per_pid"],
                    "topo_wrong_tr": tr["wrong_transitions"],
                }
            )
            csv_rows.append({"model": label, "kind": "association_app", **ar})
            csv_rows.append({"model": label, "kind": "association_topo", **tr})
            print(
                f"[{label}] cos={ct:.2f} app_fp={ar['false_merges_fp']:2d} app_f05={ar['f05']:.3f} "
                f"topo_fp={tr['false_merges_fp']:2d} topo_f05={tr['f05']:.3f}",
                flush=True,
            )
        assoc_sweep_by_model[label] = assoc_rows

        # Margin sensitivity in association.
        am_rows = []
        for ct in [0.80, 0.84, 0.86, 0.88] if label == "epoch5" else [0.70, 0.86, 0.90]:
            st = (ct + 1.0) / 2.0
            for sm in [0.005, 0.01, 0.02, 0.03]:
                ar = eval_association_point(
                    tracks,
                    segments,
                    None,
                    app_mat,
                    gt_pairs,
                    labeled_idx,
                    labeled_cross_pairs,
                    multi_pids,
                    pid_to_indices,
                    min_score=st,
                    margin=sm,
                    strict=False,
                )
                tr = eval_association_point(
                    tracks,
                    segments,
                    graph,
                    topo_strict,
                    gt_pairs,
                    labeled_idx,
                    labeled_cross_pairs,
                    multi_pids,
                    pid_to_indices,
                    min_score=st,
                    margin=sm,
                    strict=True,
                )
                am_rows.append(
                    {"cos": ct, "score": st, "margin": sm, "app": ar, "topo": tr}
                )
        margin_ablation[f"{label}_association"] = am_rows

        # 5-fold grouped cross-validation on development PIDs.
        cv_results[label] = {
            "cap_1pct_wrong_accept": run_grouped_cv(
                qs,
                cos_grid=cos_sweep,
                margin_grid=[0.02, 0.03, 0.04],
                max_wrong_accept=0.01,
                k=5,
                seed=42,
            ),
            "cap_2pct_wrong_accept": run_grouped_cv(
                qs,
                cos_grid=cos_sweep,
                margin_grid=[0.02, 0.03, 0.04],
                max_wrong_accept=0.02,
                k=5,
                seed=42,
            ),
        }

        # Journey continuation.
        journey_results[label] = {
            str(ct): eval_journey_continuation(
                topo_mat,
                tracks,
                q_indices,
                score_threshold=(ct + 1.0) / 2.0,
                score_margin=MARGIN,
            )
            for ct in [0.70, 0.82, 0.84, 0.86, 0.88, 0.89, 0.90]
        }

        # Three-tier confidence.
        three_tier[label] = (
            [
                eval_three_tier(qs, abs_s, high_cos=hc, high_margin=hm, med_cos=mc)
                for hc, hm, mc in [
                    (0.84, 0.02, 0.72),
                    (0.86, 0.02, 0.74),
                    (0.88, 0.02, 0.76),
                    (0.88, 0.04, 0.76),
                    (0.89, 0.02, 0.76),
                    (0.895, 0.02, 0.76),
                    (0.90, 0.02, 0.78),
                ]
            ]
            if label == "epoch5"
            else [
                eval_three_tier(
                    qs, abs_s, high_cos=0.70, high_margin=0.02, med_cos=0.60
                )
            ]
        )

        # Search latency.
        times = []
        for qi in q_indices[:: max(1, len(q_indices) // 60)][:60]:
            t0 = time.perf_counter()
            _ = np.argsort(-cos_mat[qi], kind="stable")[:10]
            times.append((time.perf_counter() - t0) * 1000.0)
        search_latency[label] = {
            "median_ms": round(float(np.median(times)), 4),
            "p95_ms": round(float(np.percentile(times, 95)), 4),
        }

    f_prod_q = next(
        r for r in q_sweep_by_model["frozen"] if r["cosine_threshold"] == 0.7
    )
    e_prod_q = next(
        r for r in q_sweep_by_model["epoch5"] if r["cosine_threshold"] == 0.7
    )
    eligible_q = [
        r
        for r in q_sweep_by_model["epoch5"]
        if r["absent_far"] <= f_prod_q["absent_far"] + 1e-12
        and r["wrong_accept_rate"] <= f_prod_q["wrong_accept_rate"] + 1e-12
    ]
    best_q = (
        max(eligible_q, key=lambda r: (r["f05"], r["recall"]))
        if eligible_q
        else q_sweep_by_model["epoch5"][-1]
    )

    f_prod_a = next(
        r for r in assoc_sweep_by_model["frozen"] if r["cosine_threshold"] == 0.7
    )
    eligible_a = [
        r
        for r in assoc_sweep_by_model["epoch5"]
        if r["app_false_merges"] <= f_prod_a["app_false_merges"]
        and r["topo_false_merges"] <= f_prod_a["topo_false_merges"]
    ]
    best_a = (
        max(eligible_a, key=lambda r: (r["topo_f05"], r["app_f05"], r["topo_recall"]))
        if eligible_a
        else assoc_sweep_by_model["epoch5"][-1]
    )
    eq_cov_e = min(
        q_sweep_by_model["epoch5"],
        key=lambda r: abs(r["auto_coverage"] - f_prod_q["auto_coverage"]),
    )

    all_keys = sorted({k for r in csv_rows for k in r})
    csv_path = out / "sweep.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=all_keys)
        writer.writeheader()
        writer.writerows(csv_rows)

    save_plots(
        out / "plots",
        q_sweep_by_model,
        assoc_sweep_by_model,
        pair_curves,
        prod_cos,
        best_a["cosine_threshold"],
    )

    report = {
        "schema": "epoch5-phase5a-calibration-v1",
        "scope": args.scope,
        "runtime_seconds": round(time.perf_counter() - t_start, 2),
        "manifest": {
            "fixture": str(fix_path),
            "fixture_sha256": sha256_file(fix_path),
            "embedding_sha256": emb_hashes,
            "model_ids": model_ids,
            "topology_graph_id": fixture["topology_graph_id"],
        },
        "protocol": {
            "production_defaults": {
                "association_min_score": MIN_SCORE,
                "association_margin": MARGIN,
                "equivalent_cosine_threshold": prod_cos,
                "equivalent_cosine_margin": prod_cos_margin,
            },
            "disclosure": (
                "All 81 cross-camera PIDs and 17 absent PIDs come from Sequence 1 "
                "frames 7800-9599 (Phase 4 exploratory window). Sealed held-out (48), "
                "faculty (10), and Sequence 2 identities were NOT accessed. "
                "5-fold grouped CV keeps all tracks of each PID in one fold."
            ),
            "absent_sample_warning": (
                "Only 17 absent-person tracks exist in this window (1/17 = 5.88% "
                "granularity). Do NOT claim low absent-FAR statistically from n=17."
            ),
            "selection_criteria": (
                "Reduce false merges and wrong automatic accepts to <= frozen "
                "baseline while maximizing F0.5 and maintaining useful recall/coverage."
            ),
        },
        "counts": {
            "tracks": len(tracks),
            "labeled_tracks": len(labeled_idx),
            "cross_cam_queries": len(q_indices),
            "unique_query_pids": len({tracks[i]["gt_pid"] for i in q_indices}),
            "absent_tracks": len(abs_indices),
            "gt_cross_cam_pairs": len(gt_pairs),
        },
        "pair_roc_pr": {
            k: {
                "roc_auc": v["roc_auc"],
                "pr_auc": v["pr_auc"],
                "positive_pairs": v["positive_pairs"],
                "negative_pairs": v["negative_pairs"],
            }
            for k, v in pair_curves.items()
        },
        "operating_points": {
            "frozen_prod_query": f_prod_q,
            "epoch5_prod_query": e_prod_q,
            "epoch5_best_query_at_frozen_far": best_q,
            "epoch5_at_frozen_coverage": eq_cov_e,
            "frozen_prod_association": f_prod_a,
            "epoch5_prod_association": next(
                r
                for r in assoc_sweep_by_model["epoch5"]
                if r["cosine_threshold"] == 0.7
            ),
            "epoch5_best_association_le_frozen_fp": best_a,
        },
        "query_sweep": q_sweep_by_model,
        "association_sweep": assoc_sweep_by_model,
        "margin_ablation": margin_ablation,
        "grouped_cv": cv_results,
        "journey_continuation": journey_results,
        "three_tier_confidence": three_tier,
        "search_latency": search_latency,
    }
    json_path = out / "calibration.json"
    json_path.write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"DONE in {report['runtime_seconds']}s -> {json_path}", flush=True)


if __name__ == "__main__":
    main()
