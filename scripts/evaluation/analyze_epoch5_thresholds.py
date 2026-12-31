"""Threshold calibration and similarity distribution analysis for Phase 4F.

Calibrates proposed operating thresholds on the development subset
(validation-split identities) and evaluates them out-of-sample on non-split
identities, keeping production defaults unchanged.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from app.association.resolve import MIN_SCORE
from app.reid.search import unit


def pairwise_scores(
    vectors: np.ndarray, tracks: list[dict], pid_filter: set[int] | None = None
) -> tuple[np.ndarray, np.ndarray]:
    idxs = [
        i
        for i, t in enumerate(tracks)
        if t["gt_pid"] is not None and (pid_filter is None or t["gt_pid"] in pid_filter)
    ]
    if len(idxs) < 2:
        return np.array([]), np.array([])
    mat = np.clip(vectors[idxs] @ vectors[idxs].T, -1.0, 1.0)
    pos, neg = [], []
    for a in range(len(idxs)):
        ta = tracks[idxs[a]]
        for b in range(a + 1, len(idxs)):
            tb = tracks[idxs[b]]
            if ta["camera"] == tb["camera"]:
                continue
            if ta["gt_pid"] == tb["gt_pid"]:
                pos.append(float(mat[a, b]))
            else:
                neg.append(float(mat[a, b]))
    return np.asarray(pos, dtype=np.float64), np.asarray(neg, dtype=np.float64)


def sweep_thresholds(pos: np.ndarray, neg: np.ndarray, thresholds: np.ndarray) -> dict:
    if len(pos) == 0 or len(neg) == 0:
        return {}
    tpr = np.array([(pos >= t).mean() for t in thresholds])
    fpr = np.array([(neg >= t).mean() for t in thresholds])  # FAR
    fnr = 1.0 - tpr  # FRR
    tp = np.array([(pos >= t).sum() for t in thresholds], dtype=np.float64)
    fp = np.array([(neg >= t).sum() for t in thresholds], dtype=np.float64)
    prec = np.divide(tp, tp + fp, out=np.zeros_like(tp), where=(tp + fp) > 0)
    rec = tpr
    f1 = np.divide(
        2 * prec * rec, prec + rec, out=np.zeros_like(tp), where=(prec + rec) > 0
    )

    # EER (minimum |FAR - FRR|).
    eer_i = int(np.argmin(np.abs(fpr - fnr)))
    f1_i = int(np.argmax(f1))
    # Highest recall at FAR <= 1% and <= 5%.
    far1_cand = np.flatnonzero(fpr <= 0.01)
    far5_cand = np.flatnonzero(fpr <= 0.05)
    far1_i = int(far1_cand[0]) if len(far1_cand) else len(thresholds) - 1
    far5_i = int(far5_cand[0]) if len(far5_cand) else len(thresholds) - 1

    # ROC-AUC and PR-AUC (trapezoidal).
    order_roc = np.argsort(fpr)
    roc_auc = float(np.trapz(tpr[order_roc], fpr[order_roc]))
    order_pr = np.argsort(rec)
    pr_auc = float(np.trapz(prec[order_pr], rec[order_pr]))

    def point(idx: int) -> dict:
        t = float(thresholds[idx])
        return {
            "cosine_threshold": round(t, 4),
            "association_score_equiv": round((t + 1.0) / 2.0, 4),
            "tpr_recall": round(float(tpr[idx]), 4),
            "fpr_far": round(float(fpr[idx]), 4),
            "fnr_frr": round(float(fnr[idx]), 4),
            "precision": round(float(prec[idx]), 4),
            "f1": round(float(f1[idx]), 4),
        }

    return {
        "thresholds": thresholds,
        "tpr": tpr,
        "fpr": fpr,
        "fnr": fnr,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "roc_auc": round(roc_auc, 5),
        "pr_auc": round(pr_auc, 5),
        "eer": point(eer_i),
        "max_f1": point(f1_i),
        "far_1pct": point(far1_i),
        "far_5pct": point(far5_i),
    }


def eval_point(pos: np.ndarray, neg: np.ndarray, t: float) -> dict:
    if len(pos) == 0 or len(neg) == 0:
        return {}
    tp = int((pos >= t).sum())
    fn = int((pos < t).sum())
    fp = int((neg >= t).sum())
    tn = int((neg < t).sum())
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {
        "cosine_threshold": round(t, 4),
        "association_score_equiv": round((t + 1.0) / 2.0, 4),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "far": round(fp / (fp + tn), 5),
        "frr": round(fn / (tp + fn), 5),
    }


def save_plots(
    plots_dir: Path,
    scope_name: str,
    curves: dict[str, dict],
    dists: dict[str, tuple[np.ndarray, np.ndarray]],
    default_cos: float,
) -> None:
    plots_dir.mkdir(parents=True, exist_ok=True)
    colors = {"frozen": "#4b5563", "epoch5": "#0d9488"}

    # 1. Similarity distributions (genuine vs impostor)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, label in zip(axes, ("frozen", "epoch5"), strict=True):
        pos, neg = dists[label]
        ax.hist(
            neg,
            bins=40,
            range=(-0.2, 1.0),
            density=True,
            alpha=0.55,
            color="#94a3b8",
            label=f"Impostor (n={len(neg)})",
        )
        ax.hist(
            pos,
            bins=40,
            range=(-0.2, 1.0),
            density=True,
            alpha=0.65,
            color=colors[label],
            label=f"Genuine (n={len(pos)})",
        )
        ax.axvline(
            default_cos,
            color="#dc2626",
            linestyle="--",
            linewidth=1.2,
            label=f"Prod default ({default_cos:.2f})",
        )
        ax.set_title(f"{label.capitalize()} — {scope_name}")
        ax.set_xlabel("Cross-camera cosine similarity")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("Density")
    fig.tight_layout()
    fig.savefig(plots_dir / "similarity_distributions.png", dpi=150)
    plt.close(fig)

    # 2. ROC & PR curves
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
    for label in ("frozen", "epoch5"):
        c = curves[label]
        axes[0].plot(
            c["fpr"],
            c["tpr"],
            color=colors[label],
            linewidth=2,
            label=f"{label} (AUC={c['roc_auc']:.3f})",
        )
        axes[1].plot(
            c["recall"],
            c["precision"],
            color=colors[label],
            linewidth=2,
            label=f"{label} (AP={c['pr_auc']:.3f})",
        )
    axes[0].plot([0, 1], [0, 1], "k:", linewidth=1)
    axes[0].set_title(f"ROC Curve — {scope_name}")
    axes[0].set_xlabel("False Accept Rate (FPR)")
    axes[0].set_ylabel("True Accept Rate (TPR)")
    axes[0].legend(fontsize=9)
    axes[0].grid(alpha=0.25)
    axes[1].set_title(f"Precision-Recall Curve — {scope_name}")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend(fontsize=9)
    axes[1].grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(plots_dir / "roc_pr_curves.png", dpi=150)
    plt.close(fig)

    # 3. Threshold vs FAR / FRR
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2), sharey=True)
    for ax, label in zip(axes, ("frozen", "epoch5"), strict=True):
        c = curves[label]
        ax.plot(
            c["thresholds"],
            c["fpr"],
            color="#dc2626",
            linewidth=1.8,
            label="FAR (impostor accepted)",
        )
        ax.plot(
            c["thresholds"],
            c["fnr"],
            color="#2563eb",
            linewidth=1.8,
            label="FRR (genuine rejected)",
        )
        ax.axvline(
            default_cos,
            color="#6b7280",
            linestyle="--",
            linewidth=1.2,
            label=f"Prod default ({default_cos:.2f})",
        )
        ax.axvline(
            c["eer"]["cosine_threshold"],
            color="#059669",
            linestyle=":",
            linewidth=1.3,
            label=f"EER ({c['eer']['cosine_threshold']:.2f})",
        )
        ax.set_title(f"FAR / FRR vs Threshold — {label}")
        ax.set_xlabel("Cosine threshold")
        ax.legend(fontsize=8)
        ax.grid(alpha=0.25)
    axes[0].set_ylabel("Error rate")
    fig.tight_layout()
    fig.savefig(plots_dir / "threshold_far_frr.png", dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/experiments/clipreid_epoch5_pilot.yaml"),
    )
    parser.add_argument(
        "--scope", required=True, choices=["pilot_2cam", "expansion_8cam"]
    )
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    output_dir = Path(cfg["output_dir"])
    fixture = json.loads(
        (output_dir / "fixtures" / f"{args.scope}.json").read_text(encoding="utf-8")
    )
    tracks = fixture["tracks"]

    val_pids = {t["gt_pid"] for t in tracks if t["split_tag"] == "validation"}
    fresh_pids = {t["gt_pid"] for t in tracks if t["split_tag"] == "unseen_non_split"}
    default_cos = 2.0 * MIN_SCORE - 1.0  # 0.70
    thresholds = np.linspace(0.0, 0.99, 199)

    summary = {
        "schema": "epoch5-phase4-thresholds-v1",
        "scope": args.scope,
        "calibration_note": (
            "Thresholds are calibrated ONLY on the validation-split PIDs and evaluated "
            "separately on unseen non-split PIDs. Production defaults are NOT modified."
        ),
        "production_default_cosine": default_cos,
        "calibration_pids": len(val_pids),
        "out_of_sample_pids": len(fresh_pids),
        "models": {},
    }
    curves_all = {}
    dists_all = {}

    for role, label in (("control", "frozen"), ("candidate", "epoch5")):
        with np.load(
            output_dir / "embeddings" / args.scope / f"{role}.npz", allow_pickle=False
        ) as data:
            vecs = unit(data["track_vectors"])
        pos_all, neg_all = pairwise_scores(vecs, tracks, None)
        pos_cal, neg_cal = pairwise_scores(vecs, tracks, val_pids)
        pos_oos, neg_oos = pairwise_scores(vecs, tracks, fresh_pids)

        sw_all = sweep_thresholds(pos_all, neg_all, thresholds)
        sw_cal = sweep_thresholds(pos_cal, neg_cal, thresholds)
        curves_all[label] = sw_all
        dists_all[label] = (pos_all, neg_all)

        proposed_t = sw_cal["far_1pct"]["cosine_threshold"] if sw_cal else default_cos
        proposed_f1_t = sw_cal["max_f1"]["cosine_threshold"] if sw_cal else default_cos
        summary["models"][label] = {
            "all_pairs": {
                "positive": len(pos_all),
                "negative": len(neg_all),
                "roc_auc": sw_all.get("roc_auc"),
                "pr_auc": sw_all.get("pr_auc"),
                "at_prod_default": eval_point(pos_all, neg_all, default_cos),
                "eer": sw_all.get("eer"),
                "max_f1": sw_all.get("max_f1"),
                "far_1pct": sw_all.get("far_1pct"),
                "far_5pct": sw_all.get("far_5pct"),
            },
            "calibrated_on_validation_split": {
                "positive": len(pos_cal),
                "negative": len(neg_cal),
                "eer": sw_cal.get("eer"),
                "max_f1": sw_cal.get("max_f1"),
                "far_1pct": sw_cal.get("far_1pct"),
                "far_5pct": sw_cal.get("far_5pct"),
            },
            "evaluated_on_unseen_non_split": {
                "positive": len(pos_oos),
                "negative": len(neg_oos),
                "at_prod_default": eval_point(pos_oos, neg_oos, default_cos),
                "at_cal_far_1pct": eval_point(pos_oos, neg_oos, proposed_t),
                "at_cal_max_f1": eval_point(pos_oos, neg_oos, proposed_f1_t),
            },
        }

    plots_dir = output_dir / "plots" / args.scope
    save_plots(plots_dir, args.scope, curves_all, dists_all, default_cos)

    out_json = output_dir / "results" / args.scope / "thresholds.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(f"Wrote {out_json} and plots under {plots_dir}")


if __name__ == "__main__":
    main()
