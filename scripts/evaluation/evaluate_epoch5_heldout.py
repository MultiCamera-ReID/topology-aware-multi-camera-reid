"""Phase 6A M17b independent held-out evaluation (Frozen vs Epoch 5).

Reads the locked sequence_1_heldout.csv manifest read-only, runs leakage and
integrity audits (PIDs only for faculty — zero faculty images opened),
extracts lossless crops to gitignored artifacts/epoch5_phase6a/crops/, runs
each encoder in its own sequential subprocess under .venv-worker to bound RAM,
and computes retrieval, paired, bootstrap-CI, and frozen-threshold metrics.

Never modifies original images, manifests, model weights, or Phase 4/5 outputs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = Path.home() / "SCOUT_local"
PARTITIONS_DIR = REPO_ROOT / "artifacts/scout-partitions"
HELDOUT_CSV = PARTITIONS_DIR / "sequence_1_heldout.csv"
FACULTY_CSV = PARTITIONS_DIR / "sequence_1_faculty.csv"
DEV_CSV = REPO_ROOT / "artifacts/m17a/development.csv"
EXPANDED_CSV = DATA_ROOT / "preservation/train_candidates.filtered.csv"
PHASE4_PILOT = REPO_ROOT / "artifacts/epoch5_phase4/fixtures/pilot_2cam.json"
PHASE4_EXP = REPO_ROOT / "artifacts/epoch5_phase4/fixtures/expansion_8cam.json"
POLICY_YAML = REPO_ROOT / "configs/experiments/clipreid_epoch5_thresholds.yaml"
PROTOCOL_DOC = REPO_ROOT / "docs/architecture/CLIPREID_EPOCH5_PHASE6A_PROTOCOL.md"
REGISTRY_DIR = REPO_ROOT / "artifacts/replay05/registry"
OUT_DIR = REPO_ROOT / "artifacts/epoch5_phase6a"
CROPS_DIR = OUT_DIR / "crops"

EXPECTED_SHA = {
    "heldout_csv": "7f18c5e12608e92814f30caac6db5e7c8dd2917ea8209b6f685679e0454bf351",
    "faculty_csv": "80c74d02336ce6003ba5efedb80761e367f0e36fd19ec0c52a2cd85b40c30f38",
    "development_csv": "e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38",
    "expanded_csv": "6101d7472bcb63deb73015753932290cf4bb8e3703053c4d8620b582bb0fc523",
    "policy_yaml": "c7161f37f8639d0cef9ef48c0d3fdd162a41ee5ab5a6ea943532ef1afbf3754a",
    "base_weights": "5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f",
    "epoch5_npz": "9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb",
    "epoch5_model_json": "f07c23eccc292842228a52cc0e6b636c4b2c70c8499a9a0e37616a519dfed853",
}
EPOCH5_ID = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
FROZEN_ID = "cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec"


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ensure_junction(link: Path, target: Path) -> bool:
    if os.path.lexists(link):
        cur = os.path.normcase(os.readlink(link)).removeprefix("\\\\?\\")
        want = os.path.normcase(os.path.abspath(target))
        if cur != want:
            raise RuntimeError(f"Unexpected existing junction {link} -> {cur}")
        return False
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", os.path.abspath(link), os.path.abspath(target)],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    return True


def remove_junction(link: Path) -> None:
    if os.path.lexists(link):
        subprocess.run(["cmd", "/c", "rmdir", os.path.abspath(link)], check=True)


def verify_locked_hashes() -> dict[str, str]:
    checks = {
        "heldout_csv": HELDOUT_CSV,
        "faculty_csv": FACULTY_CSV,
        "development_csv": DEV_CSV,
        "expanded_csv": EXPANDED_CSV,
        "policy_yaml": POLICY_YAML,
        "base_weights": REPO_ROOT / "models/ViT-B-16.pt",
        "epoch5_npz": REGISTRY_DIR / EPOCH5_ID / "visual.npz",
        "epoch5_model_json": REGISTRY_DIR / EPOCH5_ID / "model.json",
    }
    observed: dict[str, str] = {}
    for key, path in checks.items():
        if not path.is_file():
            raise FileNotFoundError(f"Missing locked file {key}: {path}")
        digest = sha256_file(path)
        if digest != EXPECTED_SHA[key]:
            raise ValueError(
                f"SHA-256 mismatch for {key}: got {digest}, expected {EXPECTED_SHA[key]}"
            )
        observed[key] = digest
    observed["protocol_doc"] = sha256_file(PROTOCOL_DOC)
    return observed


def run_audit_and_extract() -> tuple[dict, dict]:
    """Audit leakage/integrity and extract lossless crops to CROPS_DIR."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CROPS_DIR.mkdir(parents=True, exist_ok=True)

    with HELDOUT_CSV.open(newline="", encoding="utf-8") as f:
        heldout_rows = list(csv.DictReader(f))
    if not heldout_rows:
        raise ValueError("Empty held-out manifest")

    # PIDs from train/val, expanded, faculty (NO faculty images opened!)
    with DEV_CSV.open(newline="", encoding="utf-8") as f:
        dev_rows = list(csv.DictReader(f))
    train_pids = {int(r["pid"]) for r in dev_rows if r["split"] == "train"}
    val_pids = {int(r["pid"]) for r in dev_rows if r["split"] == "validation"}
    dev_crop_hashes = {r["sha256"] for r in dev_rows}

    with EXPANDED_CSV.open(newline="", encoding="utf-8") as f:
        exp_rows = list(csv.DictReader(f))
    expanded_pids = {int(r["pid"]) for r in exp_rows if r["sequence"] == "sequence_1"}
    expanded_crop_hashes = {r["sha256"] for r in exp_rows}

    with FACULTY_CSV.open(newline="", encoding="utf-8") as f:
        faculty_pids = {int(r["pid"]) for r in csv.DictReader(f)}

    phase4_frames: set[int] = set()
    for p4_path in (PHASE4_PILOT, PHASE4_EXP):
        if p4_path.is_file():
            data = json.loads(p4_path.read_text(encoding="utf-8"))
            for t in data.get("tracks", []):
                for fr in range(int(t["start_frame"]), int(t["end_frame"]) + 1):
                    phase4_frames.add(fr)

    heldout_pids = {int(r["pid"]) for r in heldout_rows}
    heldout_frames = {int(r["frame"]) for r in heldout_rows}
    row_keys = set()
    dup_rows = 0
    missing_images = []
    invalid_boxes = []
    crop_hashes: dict[str, list[str]] = defaultdict(list)
    cams_per_pid: dict[int, set[int]] = defaultdict(set)
    role_counts = Counter()

    # Cache opened source image dimensions/handles per path (538 JPEGs)
    rows_by_path: dict[str, list[tuple[int, dict]]] = defaultdict(list)
    for idx, r in enumerate(heldout_rows):
        rows_by_path[r["path"]].append((idx, r))

    extracted: dict[int, dict] = {}
    for rel_path, items in sorted(rows_by_path.items()):
        src = DATA_ROOT / rel_path
        if not src.is_file():
            missing_images.append(rel_path)
            continue
        with Image.open(src) as img:
            img_rgb = img.convert("RGB")
            iw, ih = img_rgb.size
            for idx, r in items:
                pid = int(r["pid"])
                cam = int(r["camera"])
                frame = int(r["frame"])
                x, y, w, h = int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])
                role = r["role"].strip().lower()
                if role not in {"query", "gallery"}:
                    raise ValueError(f"Invalid role {role!r} at row {idx}")
                rk = (role, pid, cam, frame, x, y, w, h)
                if rk in row_keys:
                    dup_rows += 1
                row_keys.add(rk)
                if not (
                    w > 0 and h > 0 and 0 <= x < x + w <= iw and 0 <= y < y + h <= ih
                ):
                    invalid_boxes.append(
                        {
                            "row": idx,
                            "path": rel_path,
                            "box": [x, y, w, h],
                            "size": [iw, ih],
                        }
                    )
                    continue
                crop_name = f"{role}_p{pid}_c{cam}_f{frame}_{x}_{y}_{w}_{h}.png"
                crop_path = CROPS_DIR / crop_name
                if not crop_path.is_file():
                    img_rgb.crop((x, y, x + w, y + h)).save(crop_path, format="PNG")
                c_sha = sha256_file(crop_path)
                crop_hashes[c_sha].append(crop_name)
                cams_per_pid[pid].add(cam)
                role_counts[role] += 1
                extracted[idx] = {
                    "index": idx,
                    "role": role,
                    "pid": pid,
                    "camera": cam,
                    "frame": frame,
                    "box": [x, y, w, h],
                    "source_path": rel_path,
                    "crop_path": str(crop_path),
                    "sha256": c_sha,
                }

    ordered_items = [extracted[i] for i in sorted(extracted)]
    queries = [it for it in ordered_items if it["role"] == "query"]
    gallery = [it for it in ordered_items if it["role"] == "gallery"]

    # Check every query has >=1 cross-camera positive
    queries_missing_pos = []
    for q in queries:
        has_pos = any(
            g["pid"] == q["pid"] and g["camera"] != q["camera"] for g in gallery
        )
        if not has_pos:
            queries_missing_pos.append(q["index"])

    q_hashes = {it["sha256"] for it in queries}
    g_hashes = {it["sha256"] for it in gallery}
    all_hashes = q_hashes | g_hashes
    dup_within_heldout = {k: v for k, v in crop_hashes.items() if len(v) > 1}
    single_cam_pids = sorted(pid for pid, cs in cams_per_pid.items() if len(cs) < 2)

    # Check unique source frames overlapping across roles (informational — same frame can hold multiple people)
    q_frames = {(it["camera"], it["frame"]) for it in queries}
    g_frames = {(it["camera"], it["frame"]) for it in gallery}

    audit = {
        "total_manifest_rows": len(heldout_rows),
        "extracted_rows": len(ordered_items),
        "unique_source_jpegs": len(rows_by_path),
        "missing_images": len(missing_images),
        "invalid_boxes": len(invalid_boxes),
        "duplicate_manifest_rows": dup_rows,
        "role_counts": dict(role_counts),
        "unique_pids": len(heldout_pids),
        "cameras": sorted({it["camera"] for it in ordered_items}),
        "frame_range": [min(heldout_frames), max(heldout_frames)],
        "single_camera_pids": single_cam_pids,
        "queries_missing_cross_cam_positive": queries_missing_pos,
        "pid_overlaps": {
            "train_301": len(heldout_pids & train_pids),
            "validation_42": len(heldout_pids & val_pids),
            "expanded_1127": len(heldout_pids & expanded_pids),
            "faculty_10_pids_only": len(heldout_pids & faculty_pids),
        },
        "frame_overlap_with_phase4": len(heldout_frames & phase4_frames),
        "crop_hash_overlaps": {
            "query_vs_gallery": len(q_hashes & g_hashes),
            "heldout_vs_development": len(all_hashes & dev_crop_hashes),
            "heldout_vs_expanded": len(all_hashes & expanded_crop_hashes),
            "duplicate_groups_within_heldout": len(dup_within_heldout),
        },
        "shared_cam_frame_between_query_and_gallery": len(q_frames & g_frames),
        "integrity_pass": (
            len(missing_images) == 0
            and len(invalid_boxes) == 0
            and dup_rows == 0
            and len(queries_missing_pos) == 0
            and len(heldout_pids & train_pids) == 0
            and len(heldout_pids & val_pids) == 0
            and len(heldout_pids & expanded_pids) == 0
            and len(heldout_pids & faculty_pids) == 0
            and len(q_hashes & g_hashes) == 0
            and len(all_hashes & dev_crop_hashes) == 0
            and len(all_hashes & expanded_crop_hashes) == 0
        ),
    }

    manifest = {"queries": queries, "gallery": gallery, "all": ordered_items}
    (OUT_DIR / "leakage_audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "query_gallery_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return audit, manifest


def encode_one_model(
    model_key: str, out_npy: Path, meta_json: Path, batch_size: int
) -> None:
    """Subprocess entrypoint: load ONE registered encoder on CPU and save unit embeddings."""
    import psutil

    sys.path.insert(0, str(REPO_ROOT))
    from app.reid import registry

    manifest = json.loads(
        (OUT_DIR / "query_gallery_manifest.json").read_text(encoding="utf-8")
    )
    paths = [Path(it["crop_path"]) for it in manifest["all"]]
    proc = psutil.Process()

    reg_link = REPO_ROOT / "artifacts/encoders"
    created = ensure_junction(reg_link, REGISTRY_DIR)
    try:
        model_id = None if model_key == "frozen" else EPOCH5_ID
        t0 = time.perf_counter()
        cfg = registry.verified_model(model_id)
        encoder = registry.build(cfg, device="cpu")
        load_s = time.perf_counter() - t0
        rss_after_load = proc.memory_info().rss / (1024 * 1024)

        t1 = time.perf_counter()
        vecs = encoder.encode(paths, batch_size=batch_size).astype(np.float32)
        enc_s = time.perf_counter() - t1
        peak_rss = proc.memory_info().rss / (1024 * 1024)

        assert vecs.shape == (len(paths), 1280)
        assert np.isfinite(vecs).all()
        norms = np.linalg.norm(vecs, axis=1)
        assert np.allclose(norms, 1.0, atol=1e-4)

        np.save(out_npy, vecs)
        meta = {
            "model_key": model_key,
            "model_id": registry.fingerprint(cfg),
            "preprocessing": registry.appearance_preprocessing("training" in cfg),
            "count": len(paths),
            "dimensions": 1280,
            "batch_size": batch_size,
            "load_s": round(load_s, 3),
            "encode_s": round(enc_s, 3),
            "ms_per_crop": round(enc_s * 1000.0 / len(paths), 2),
            "crops_per_sec": round(len(paths) / enc_s, 2),
            "rss_after_load_mib": round(rss_after_load, 1),
            "peak_rss_mib": round(peak_rss, 1),
            "min_norm": round(float(norms.min()), 6),
            "max_norm": round(float(norms.max()), 6),
        }
        meta_json.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(meta, indent=2))
    finally:
        if created:
            remove_junction(reg_link)


def score_model(
    vecs: np.ndarray,
    manifest: dict,
    policy,
    *,
    tag: str,
) -> tuple[dict, list[dict]]:
    sys.path.insert(0, str(REPO_ROOT))
    from app.association.policy import classify_confidence, score_from_cosine
    from app.reid.metrics import retrieval

    queries = manifest["queries"]
    gallery = manifest["gallery"]
    idx_map = {it["index"]: i for i, it in enumerate(manifest["all"])}
    q_idx = [idx_map[it["index"]] for it in queries]
    g_idx = [idx_map[it["index"]] for it in gallery]
    q_vecs = vecs[q_idx]
    g_vecs = vecs[g_idx]
    sim = q_vecs @ g_vecs.T

    q_tuples = [
        (it["index"], it["pid"], it["camera"], it["crop_path"]) for it in queries
    ]
    g_tuples = [
        (it["index"], it["pid"], it["camera"], it["crop_path"]) for it in gallery
    ]
    base_metrics = retrieval(sim, q_tuples, g_tuples)

    per_query = []
    cmc_hits = np.zeros(20, dtype=np.float64)
    rr_list = []
    cam_stats: dict[int, list[tuple[int, float]]] = defaultdict(list)
    pair_stats: dict[str, list[tuple[int, float]]] = defaultdict(list)
    pid_stats: dict[int, list[tuple[int, float]]] = defaultdict(list)

    # Threshold acceptance counters (simulated eligibility vs actual review-only)
    tier_counts = Counter()
    tier_counts_naive = Counter()
    tp = fp = fn = 0
    tp_naive = fp_naive = fn_naive = 0

    for qi, q in enumerate(queries):
        row = sim[qi]
        order = np.argsort(-row, kind="stable")
        elig = [gi for gi in order if gallery[gi]["camera"] != q["camera"]]
        hits = [gallery[gi]["pid"] == q["pid"] for gi in elig]
        pos = np.flatnonzero(hits) + 1
        r1 = int(pos[0] == 1)
        ap = float(np.mean(np.arange(1, len(pos) + 1) / pos))
        rr = float(1.0 / pos[0])
        rr_list.append(rr)
        for k in range(20):
            if pos[0] <= k + 1:
                cmc_hits[k] += 1.0

        cam_stats[q["camera"]].append((r1, ap))
        pid_stats[q["pid"]].append((r1, ap))
        pos_cams = sorted(
            {gallery[gi]["camera"] for gi in elig if gallery[gi]["pid"] == q["pid"]}
        )
        for pc in pos_cams:
            pair_stats[f"{q['camera']}->{pc}"].append((r1, ap))

        # Threshold policy evaluation on cross-camera top-1
        top1_gi = elig[0]
        top1_pid = gallery[top1_gi]["pid"]
        top1_cos = float(row[top1_gi])
        top1_score = score_from_cosine(top1_cos)
        top1_correct = top1_pid == q["pid"]

        # Identity-aware runner-up (best crop of a DIFFERENT identity than top1)
        id_ru_score = None
        for gi in elig[1:]:
            if gallery[gi]["pid"] != top1_pid:
                id_ru_score = score_from_cosine(float(row[gi]))
                break
        naive_ru_score = (
            score_from_cosine(float(row[elig[1]])) if len(elig) > 1 else None
        )

        conf_id = classify_confidence(policy, top1_score, runner_up_score=id_ru_score)
        conf_nv = classify_confidence(
            policy, top1_score, runner_up_score=naive_ru_score
        )
        tier_counts[conf_id["tier"]] += 1
        tier_counts_naive[conf_nv["tier"]] += 1

        # Simulated automatic acceptance = tier == "high"
        if conf_id["tier"] == "high":
            if top1_correct:
                tp += 1
            else:
                fp += 1
        else:
            fn += 1

        if conf_nv["tier"] == "high":
            if top1_correct:
                tp_naive += 1
            else:
                fp_naive += 1
        else:
            fn_naive += 1

        per_query.append(
            {
                "query_index": q["index"],
                "pid": q["pid"],
                "camera": q["camera"],
                "frame": q["frame"],
                "first_hit_rank": int(pos[0]),
                "r1": r1,
                "r5": int(pos[0] <= 5),
                "r10": int(pos[0] <= 10),
                "ap": round(ap, 6),
                "rr": round(rr, 6),
                "top1_pid": top1_pid,
                "top1_cam": gallery[top1_gi]["camera"],
                "top1_cos": round(top1_cos, 6),
                "top1_score": round(top1_score, 6),
                "id_runner_up_score": round(id_ru_score, 6)
                if id_ru_score is not None
                else None,
                "top1_correct": top1_correct,
                "tier_id_aware": conf_id["tier"],
                "tier_reason": conf_id["reason"],
                "tier_naive": conf_nv["tier"],
            }
        )

    n_q = len(queries)

    def _prf(t_p: int, f_p: int, f_n: int) -> dict:
        prec = t_p / (t_p + f_p) if (t_p + f_p) else 0.0
        rec = t_p / n_q
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        return {
            "tp": t_p,
            "fp_wrong_accept": f_p,
            "rejected_or_review": f_n,
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
            "wrong_accept_rate": round(f_p / n_q, 6),
            "rejection_rate": round(f_n / n_q, 6),
        }

    summary = {
        "tag": tag,
        "rank_1": base_metrics["rank_1"],
        "rank_5": base_metrics["rank_5"],
        "rank_10": base_metrics["rank_10"],
        "mAP": base_metrics["mAP"],
        "mrr": float(np.mean(rr_list)),
        "cmc_1_20": [round(float(v / n_q), 6) for v in cmc_hits],
        "queries": n_q,
        "gallery": len(gallery),
        "identities": len(pid_stats),
        "policy_identity": policy.identity,
        "policy_auto_link_enabled": policy.auto_link_enabled,
        "acceptance_id_aware": {
            **_prf(tp, fp, fn),
            "high_coverage": round(tier_counts["high"] / n_q, 6),
            "review_coverage": round(tier_counts["medium"] / n_q, 6),
            "low_coverage": round(tier_counts["low"] / n_q, 6),
            "tier_counts": dict(tier_counts),
        },
        "acceptance_naive_margin": {
            **_prf(tp_naive, fp_naive, fn_naive),
            "high_coverage": round(tier_counts_naive["high"] / n_q, 6),
            "review_coverage": round(tier_counts_naive["medium"] / n_q, 6),
            "low_coverage": round(tier_counts_naive["low"] / n_q, 6),
            "tier_counts": dict(tier_counts_naive),
        },
        "per_camera": {
            str(cam): {
                "queries": len(vals),
                "rank_1": round(float(np.mean([v[0] for v in vals])), 6),
                "mAP": round(float(np.mean([v[1] for v in vals])), 6),
            }
            for cam, vals in sorted(cam_stats.items())
        },
        "per_camera_pair": {
            k: {
                "queries": len(vals),
                "rank_1": round(float(np.mean([v[0] for v in vals])), 6),
                "mAP": round(float(np.mean([v[1] for v in vals])), 6),
            }
            for k, vals in sorted(pair_stats.items())
        },
        "per_identity": {
            str(pid): {
                "queries": len(vals),
                "rank_1": round(float(np.mean([v[0] for v in vals])), 6),
                "mAP": round(float(np.mean([v[1] for v in vals])), 6),
            }
            for pid, vals in sorted(pid_stats.items())
        },
        "absent_person_rejection": "NOT_AVAILABLE_CLOSED_SET_MANIFEST",
    }
    return summary, per_query


def identity_bootstrap(
    pq_fr: list[dict],
    pq_e5: list[dict],
    *,
    n_boot: int = 10_000,
    seed: int = 42,
) -> dict:
    """Identity-grouped nonparametric bootstrap (seed=42, 10,000 resamples)."""
    rng = np.random.default_rng(seed)
    by_pid: dict[int, list[int]] = defaultdict(list)
    for i, r in enumerate(pq_fr):
        by_pid[r["pid"]].append(i)
    pids = sorted(by_pid)
    n_pids = len(pids)

    # Pre-aggregate per-identity sums and counts for fast exact vectorized bootstrap
    fr_arr = np.array(
        [[r["r1"], r["r5"], r["r10"], r["ap"], r["rr"]] for r in pq_fr],
        dtype=np.float64,
    )
    e5_arr = np.array(
        [[r["r1"], r["r5"], r["r10"], r["ap"], r["rr"]] for r in pq_e5],
        dtype=np.float64,
    )
    pid_counts = np.array([len(by_pid[p]) for p in pids], dtype=np.float64)
    pid_fr_sum = np.array(
        [fr_arr[by_pid[p]].sum(axis=0) for p in pids], dtype=np.float64
    )
    pid_e5_sum = np.array(
        [e5_arr[by_pid[p]].sum(axis=0) for p in pids], dtype=np.float64
    )

    boot_idx = rng.integers(0, n_pids, size=(n_boot, n_pids))
    weights = pid_counts[boot_idx].sum(axis=1, keepdims=True)
    fr_b = pid_fr_sum[boot_idx].sum(axis=1) / weights
    e5_b = pid_e5_sum[boot_idx].sum(axis=1) / weights
    diff_b = e5_b - fr_b

    names = ["rank_1", "rank_5", "rank_10", "mAP", "mrr"]
    out: dict = {"n_boot": n_boot, "seed": seed, "n_identities": n_pids}
    for j, name in enumerate(names):
        out[name] = {
            "frozen_ci95": [
                round(float(np.percentile(fr_b[:, j], 2.5)), 6),
                round(float(np.percentile(fr_b[:, j], 97.5)), 6),
            ],
            "epoch5_ci95": [
                round(float(np.percentile(e5_b[:, j], 2.5)), 6),
                round(float(np.percentile(e5_b[:, j], 97.5)), 6),
            ],
            "diff_ci95": [
                round(float(np.percentile(diff_b[:, j], 2.5)), 6),
                round(float(np.percentile(diff_b[:, j], 97.5)), 6),
            ],
        }
    return out


def analyze_all() -> None:
    sys.path.insert(0, str(REPO_ROOT))
    from app.association.policy import frozen_default_policy, load_policy

    manifest = json.loads(
        (OUT_DIR / "query_gallery_manifest.json").read_text(encoding="utf-8")
    )
    fr_vecs = np.load(OUT_DIR / "embeddings_frozen.npy")
    e5_vecs = np.load(OUT_DIR / "embeddings_epoch5.npy")
    fr_meta = json.loads((OUT_DIR / "meta_frozen.json").read_text(encoding="utf-8"))
    e5_meta = json.loads((OUT_DIR / "meta_epoch5.json").read_text(encoding="utf-8"))

    fr_pol = frozen_default_policy(FROZEN_ID)
    e5_pol = load_policy(POLICY_YAML, EPOCH5_ID)

    fr_sum, pq_fr = score_model(fr_vecs, manifest, fr_pol, tag="frozen")
    e5_sum, pq_e5 = score_model(e5_vecs, manifest, e5_pol, tag="epoch5")

    corrected = [
        q["query_index"]
        for f, q in zip(pq_fr, pq_e5, strict=True)
        if f["r1"] == 0 and q["r1"] == 1
    ]
    regressed = [
        q["query_index"]
        for f, q in zip(pq_fr, pq_e5, strict=True)
        if f["r1"] == 1 and q["r1"] == 0
    ]
    both_ok = [
        q["query_index"]
        for f, q in zip(pq_fr, pq_e5, strict=True)
        if f["r1"] == 1 and q["r1"] == 1
    ]
    both_wrong = [
        q["query_index"]
        for f, q in zip(pq_fr, pq_e5, strict=True)
        if f["r1"] == 0 and q["r1"] == 0
    ]

    wtl_r1 = {"wins": 0, "ties": 0, "losses": 0}
    wtl_map = {"wins": 0, "ties": 0, "losses": 0}
    for pid in sorted(fr_sum["per_identity"]):
        f_id = fr_sum["per_identity"][pid]
        e_id = e5_sum["per_identity"][pid]
        for metric, box in (("rank_1", wtl_r1), ("mAP", wtl_map)):
            if e_id[metric] > f_id[metric] + 1e-9:
                box["wins"] += 1
            elif e_id[metric] < f_id[metric] - 1e-9:
                box["losses"] += 1
            else:
                box["ties"] += 1

    boot = identity_bootstrap(pq_fr, pq_e5, n_boot=10_000, seed=42)
    paired = {
        "corrected_by_epoch5": len(corrected),
        "regressed_by_epoch5": len(regressed),
        "correct_both": len(both_ok),
        "incorrect_both": len(both_wrong),
        "per_identity_wtl_rank1": wtl_r1,
        "per_identity_wtl_mAP": wtl_map,
    }
    failure_cases = {
        "regressed_queries": [
            q
            for f, q in zip(pq_fr, pq_e5, strict=True)
            if f["r1"] == 1 and q["r1"] == 0
        ],
        "incorrect_both_queries_count": len(both_wrong),
        "epoch5_wrong_high_confidence_id_aware": [
            q for q in pq_e5 if q["tier_id_aware"] == "high" and not q["top1_correct"]
        ],
        "frozen_wrong_high_confidence_id_aware": [
            q for q in pq_fr if q["tier_id_aware"] == "high" and not q["top1_correct"]
        ],
        "worst_epoch5_camera_pairs": sorted(
            [
                {"pair": k, **v}
                for k, v in e5_sum["per_camera_pair"].items()
                if v["queries"] >= 3
            ],
            key=lambda x: (x["rank_1"], x["mAP"]),
        )[:10],
    }

    (OUT_DIR / "rankings_frozen.json").write_text(
        json.dumps(pq_fr, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "rankings_epoch5.json").write_text(
        json.dumps(pq_e5, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "failure_cases.json").write_text(
        json.dumps(failure_cases, indent=2) + "\n", encoding="utf-8"
    )
    metrics = {
        "schema": "epoch5-phase6a-m17b-v1",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "frozen": fr_sum,
        "epoch5": e5_sum,
        "frozen_runtime": fr_meta,
        "epoch5_runtime": e5_meta,
        "paired": paired,
        "bootstrap": boot,
        "generalization_reference": {
            "validation_m17a": {
                "frozen_r1": 0.406417,
                "epoch5_r1": 0.973262,
                "frozen_mAP": 0.250197,
                "epoch5_mAP": 0.902596,
                "queries": 187,
                "ids": 42,
            },
            "phase4_8cam_app": {
                "frozen_r1": 0.4866,
                "epoch5_r1": 0.8356,
                "frozen_mAP": 0.2217,
                "epoch5_mAP": 0.7367,
                "queries": 596,
                "ids": 81,
            },
            "phase4_unseen_nonsplit": {
                "epoch5_r1": 0.8369,
                "epoch5_mAP": 0.7762,
                "queries": 331,
                "ids": 42,
            },
        },
    }
    (OUT_DIR / "metrics.json").write_text(
        json.dumps(metrics, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "frozen_r1": fr_sum["rank_1"],
                "epoch5_r1": e5_sum["rank_1"],
                "frozen_mAP": fr_sum["mAP"],
                "epoch5_mAP": e5_sum["mAP"],
                "paired": paired,
                "bootstrap_r1": boot["rank_1"],
                "bootstrap_mAP": boot["mAP"],
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=["all", "audit", "encode", "analyze"], default="all"
    )
    parser.add_argument("--model", choices=["frozen", "epoch5"], default=None)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    if args.mode == "encode":
        assert args.model in {"frozen", "epoch5"}
        encode_one_model(
            args.model,
            OUT_DIR / f"embeddings_{args.model}.npy",
            OUT_DIR / f"meta_{args.model}.json",
            args.batch_size,
        )
        return
    if args.mode == "analyze":
        analyze_all()
        return

    hashes = verify_locked_hashes()
    audit, _ = run_audit_and_extract()
    lock = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "hashes": hashes,
        "frozen_model_id": FROZEN_ID,
        "epoch5_model_id": EPOCH5_ID,
        "integrity_pass": audit["integrity_pass"],
    }
    (OUT_DIR / "protocol_lock.json").write_text(
        json.dumps(lock, indent=2) + "\n", encoding="utf-8"
    )
    print("AUDIT:", json.dumps(audit, indent=2))
    if not audit["integrity_pass"]:
        raise SystemExit("STOPPING: Held-out integrity or leakage audit FAILED!")
    if args.mode == "audit":
        return

    for model in ("frozen", "epoch5"):
        npy = OUT_DIR / f"embeddings_{model}.npy"
        meta = OUT_DIR / f"meta_{model}.json"
        if npy.is_file() and meta.is_file():
            print(f"Reusing cached {npy.name}")
            continue
        subprocess.run(
            [
                sys.executable,
                __file__,
                "--mode",
                "encode",
                "--model",
                model,
                "--batch-size",
                str(args.batch_size),
            ],
            check=True,
        )
    analyze_all()


if __name__ == "__main__":
    main()
