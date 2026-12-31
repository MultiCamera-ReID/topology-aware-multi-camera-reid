"""Phase 6B Sequence 2 exploratory separate-sequence evaluation.

Streams a locked, reproducible subset (~3,000 crops across all 22 cameras)
directly from read-only ZIP archives, verifies SHA-256 of every selected PNG,
runs Frozen and Epoch 5 sequentially in isolated .venv-worker subprocesses,
and evaluates:
  1. Global closed-set retrieval (excl. same camera, incl. 600 distractors)
  2. True destination-camera pair retrieval (dst-only gallery)
  3. Practical OPERATIONAL confidence policy (observable raw rank-2 margin only)
     vs explicitly labelled ORACLE identity-aware margin diagnostic
  4. Simulated open-set absent-person evaluation (60 disjoint PIDs, 120 queries)

Never modifies original archives, model weights, Phase 6A outputs, or defaults.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = Path.home() / "SCOUT_local/preservation"
PARTITIONS_DIR = REPO_ROOT / "artifacts/scout-partitions"
S2_CSV = PARTITIONS_DIR / "sequence_2_weak_reference.csv"
S2_SCOPE = PARTITIONS_DIR / "sequence_2_camera_scope.csv"
DEV_CSV = REPO_ROOT / "artifacts/m17a/development.csv"
POLICY_YAML = REPO_ROOT / "configs/experiments/clipreid_epoch5_thresholds.yaml"
PROTOCOL_DOC = REPO_ROOT / "docs/architecture/CLIPREID_EPOCH5_PHASE6B_PROTOCOL.md"
REGISTRY_DIR = REPO_ROOT / "artifacts/replay05/registry"
OUT_DIR = REPO_ROOT / "artifacts/epoch5_phase6b"

EXPECTED_SHA = {
    "s2_csv": "ef47590968d0c5077b2ada99c30e0c5bd8ffabb99ce8119d03c908bc71c7aabd",
    "s2_scope": "d6ceca3563d41c969d199dfb8edc98f0eb2097a44aa948d3369531c117d4334b",
    "development_csv": "e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38",
    "policy_yaml": "c7161f37f8639d0cef9ef48c0d3fdd162a41ee5ab5a6ea943532ef1afbf3754a",
    "base_weights": "5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f",
    "epoch5_npz": "9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb",
    "epoch5_model_json": "f07c23eccc292842228a52cc0e6b636c4b2c70c8499a9a0e37616a519dfed853",
}
EPOCH5_ID = "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e"
FROZEN_ID = "cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec"
SEED = 20261231
CLOSED_PIDS = 220
DISTRACTOR_PIDS = 200
ABSENT_PIDS = 60
MAX_CAMS_PER_PID = 4
MIN_PIDS_PER_CAM = 10


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def wilson_ci(k: int, n: int, z: float = 1.959964) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / denom
    return [round(max(0.0, center - half), 6), round(min(1.0, center + half), 6)]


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
        "s2_csv": S2_CSV,
        "s2_scope": S2_SCOPE,
        "development_csv": DEV_CSV,
        "policy_yaml": POLICY_YAML,
        "base_weights": REPO_ROOT / "models/ViT-B-16.pt",
        "epoch5_npz": REGISTRY_DIR / EPOCH5_ID / "visual.npz",
        "epoch5_model_json": REGISTRY_DIR / EPOCH5_ID / "model.json",
    }
    observed: dict[str, str] = {}
    for key, path in checks.items():
        digest = sha256_file(path)
        if digest != EXPECTED_SHA[key]:
            raise ValueError(f"SHA-256 mismatch for {key}: {digest}")
        observed[key] = digest
    observed["protocol_doc"] = sha256_file(PROTOCOL_DOC)
    return observed


def _pick_3(group: list[dict]) -> list[dict]:
    g = sorted(group, key=lambda r: (int(r["frame"]), r["sha256"]))
    if len(g) == 3:
        return g
    return [g[0], g[len(g) // 2], g[-1]]


def _stratum(frame: int) -> int:
    if frame < 3500:
        return 0
    if frame < 7000:
        return 1
    return 2


def build_subset() -> tuple[dict, dict]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)

    dev_shas = set()
    with DEV_CSV.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            dev_shas.add(r["sha256"])

    by_pid_cam: dict[int, dict[int, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    all_cams: set[int] = set()
    with S2_CSV.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            pid = int(r["pid"])
            cam = int(r["camera"])
            all_cams.add(cam)
            by_pid_cam[pid][cam].append(r)

    eligible_pids = sorted(
        pid
        for pid, cm in by_pid_cam.items()
        if sum(1 for rows in cm.values() if len(rows) >= 3) >= 2
    )
    rng.shuffle(eligible_pids)

    # Precompute median frame stratum per PID
    pid_stratum = {}
    pid_elig_cams = {}
    for pid in eligible_pids:
        ec = sorted(c for c, rows in by_pid_cam[pid].items() if len(rows) >= 3)
        pid_elig_cams[pid] = ec
        med_fr = float(
            np.median([int(r["frame"]) for c in ec for r in by_pid_cam[pid][c]])
        )
        pid_stratum[pid] = _stratum(int(med_fr))

    # Stage A: ensure >= MIN_PIDS_PER_CAM across all 22 cameras (rare cams first)
    selected_closed: list[int] = []
    selected_set: set[int] = set()
    cam_pid_count: Counter[int] = Counter()
    pid_chosen_cams: dict[int, list[int]] = {}

    def _choose_cams(pid: int, force_cam: int | None = None) -> list[int]:
        ec = list(pid_elig_cams[pid])
        rng.shuffle(ec)
        chosen: list[int] = []
        if force_cam is not None and force_cam in ec:
            chosen.append(force_cam)
            ec.remove(force_cam)
        # Prefer least-covered cameras first
        ec.sort(key=lambda c: (cam_pid_count[c], rng.random()))
        chosen.extend(ec[: max(0, MAX_CAMS_PER_PID - len(chosen))])
        return sorted(chosen)

    cam_order = sorted(
        all_cams, key=lambda c: sum(1 for p in eligible_pids if c in pid_elig_cams[p])
    )
    for cam in cam_order:
        for pid in eligible_pids:
            if cam_pid_count[cam] >= MIN_PIDS_PER_CAM:
                break
            if pid in selected_set or cam not in pid_elig_cams[pid]:
                continue
            cams = _choose_cams(pid, force_cam=cam)
            if len(cams) < 2:
                continue
            selected_closed.append(pid)
            selected_set.add(pid)
            pid_chosen_cams[pid] = cams
            for c in cams:
                cam_pid_count[c] += 1

    # Stage B: fill to CLOSED_PIDS stratified evenly across 3 frame strata
    remaining = [p for p in eligible_pids if p not in selected_set]
    by_strat: dict[int, list[int]] = defaultdict(list)
    for p in remaining:
        by_strat[pid_stratum[p]].append(p)
    s_idx = 0
    while len(selected_closed) < CLOSED_PIDS:
        added = False
        for offset in range(3):
            st = (s_idx + offset) % 3
            if by_strat[st]:
                pid = by_strat[st].pop(0)
                cams = _choose_cams(pid)
                selected_closed.append(pid)
                selected_set.add(pid)
                pid_chosen_cams[pid] = cams
                for c in cams:
                    cam_pid_count[c] += 1
                added = True
                break
        s_idx += 1
        if not added:
            break

    # Disjoint distractors (200 PIDs, 1 cam x 3 crops each = 600 gallery crops)
    pool_after_closed = [p for p in eligible_pids if p not in selected_set]
    distractor_pids = pool_after_closed[:DISTRACTOR_PIDS]
    used_set = selected_set | set(distractor_pids)

    # Disjoint absent open-set queries (60 PIDs, 2 cams x 1 crop = 120 absent queries)
    pool_after_dist = [p for p in eligible_pids if p not in used_set]
    absent_pids = pool_after_dist[:ABSENT_PIDS]

    # Build ordered flat items list
    items: list[dict] = []
    idx = 0
    for pid in sorted(selected_closed):
        for cam in pid_chosen_cams[pid]:
            picks = _pick_3(by_pid_cam[pid][cam])
            for pos, r in enumerate(picks):
                items.append(
                    {
                        "index": idx,
                        "subset": "closed",
                        "role": "query" if pos == 0 else "gallery",
                        "pid": pid,
                        "camera": cam,
                        "frame": int(r["frame"]),
                        "timestamp": float(r["timestamp"]),
                        "w": int(r["w"]),
                        "h": int(r["h"]),
                        "archive": r["archive"],
                        "path": r["path"],
                        "sha256": r["sha256"],
                    }
                )
                idx += 1

    for pid in sorted(distractor_pids):
        cam = int(rng.choice(pid_elig_cams[pid]))
        for r in _pick_3(by_pid_cam[pid][cam]):
            items.append(
                {
                    "index": idx,
                    "subset": "distractor",
                    "role": "gallery",
                    "pid": pid,
                    "camera": cam,
                    "frame": int(r["frame"]),
                    "timestamp": float(r["timestamp"]),
                    "w": int(r["w"]),
                    "h": int(r["h"]),
                    "archive": r["archive"],
                    "path": r["path"],
                    "sha256": r["sha256"],
                }
            )
            idx += 1

    for pid in sorted(absent_pids):
        ec = list(pid_elig_cams[pid])
        rng.shuffle(ec)
        for cam in sorted(ec[:2]):
            r = sorted(
                by_pid_cam[pid][cam], key=lambda x: (int(x["frame"]), x["sha256"])
            )[0]
            items.append(
                {
                    "index": idx,
                    "subset": "absent",
                    "role": "absent_query",
                    "pid": pid,
                    "camera": cam,
                    "frame": int(r["frame"]),
                    "timestamp": float(r["timestamp"]),
                    "w": int(r["w"]),
                    "h": int(r["h"]),
                    "archive": r["archive"],
                    "path": r["path"],
                    "sha256": r["sha256"],
                }
            )
            idx += 1

    # Verify PNG member existence + SHA-256 directly inside read-only ZIPs
    by_arch: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_arch[it["archive"]].append(it)
    sha_mismatch = 0
    missing_member = 0
    for arch, members in sorted(by_arch.items()):
        with ZipFile(DATA_ROOT / arch, "r") as zf:
            names = set(zf.namelist())
            for it in members:
                if it["path"] not in names:
                    missing_member += 1
                    continue
                raw = zf.read(it["path"])
                if hashlib.sha256(raw).hexdigest() != it["sha256"]:
                    sha_mismatch += 1

    closed_set_ids = set(selected_closed)
    dist_ids = set(distractor_pids)
    abs_ids = set(absent_pids)
    all_shas = [it["sha256"] for it in items]
    heights = [it["h"] for it in items]
    widths = [it["w"] for it in items]

    audit = {
        "seed": SEED,
        "total_items": len(items),
        "role_counts": dict(Counter(it["role"] for it in items)),
        "subset_counts": dict(Counter(it["subset"] for it in items)),
        "closed_pids": len(closed_set_ids),
        "distractor_pids": len(dist_ids),
        "absent_pids": len(abs_ids),
        "cameras_covered": len({it["camera"] for it in items}),
        "closed_pids_per_camera": {str(k): v for k, v in sorted(cam_pid_count.items())},
        "stratum_counts_closed_pids": {
            str(k): v
            for k, v in sorted(Counter(pid_stratum[p] for p in selected_closed).items())
        },
        "height_p10_p50_p90": [
            round(float(v), 1) for v in np.percentile(heights, [10, 50, 90])
        ],
        "width_p10_p50_p90": [
            round(float(v), 1) for v in np.percentile(widths, [10, 50, 90])
        ],
        "missing_zip_members": missing_member,
        "sha_mismatches": sha_mismatch,
        "dup_hashes_in_subset": len(all_shas) - len(set(all_shas)),
        "overlap_with_development_csv": len(set(all_shas) & dev_shas),
        "pid_disjoint_ok": (
            len(closed_set_ids & dist_ids) == 0
            and len(closed_set_ids & abs_ids) == 0
            and len(dist_ids & abs_ids) == 0
        ),
        "label_provenance": "automatic_weak_reference_not_manually_verified",
        "audit_pass": (
            missing_member == 0
            and sha_mismatch == 0
            and len(all_shas) == len(set(all_shas))
            and len(set(all_shas) & dev_shas) == 0
            and len(closed_set_ids & dist_ids) == 0
            and len(closed_set_ids & abs_ids) == 0
            and len(dist_ids & abs_ids) == 0
        ),
    }

    manifest = {"items": items}
    (OUT_DIR / "audit.json").write_text(
        json.dumps(audit, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return audit, manifest


def encode_from_zips(
    model_key: str, out_npy: Path, meta_json: Path, batch_size: int
) -> None:
    """Stream selected PNGs directly from read-only ZIPs and encode in chunks."""
    import psutil
    import torch

    sys.path.insert(0, str(REPO_ROOT))
    from app.reid import registry

    manifest = json.loads((OUT_DIR / "manifest.json").read_text(encoding="utf-8"))
    items = manifest["items"]
    n = len(items)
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
        peak_rss = rss_after_load

        # Group by ZIP archive for sequential I/O, restore exact manifest order
        by_arch: dict[str, list[dict]] = defaultdict(list)
        for it in items:
            by_arch[it["archive"]].append(it)

        vecs = np.zeros((n, 1280), dtype=np.float32)
        t1 = time.perf_counter()
        done = 0
        with torch.inference_mode():
            for arch, members in sorted(by_arch.items()):
                with ZipFile(DATA_ROOT / arch, "r") as zf:
                    for offset in range(0, len(members), batch_size):
                        chunk = members[offset : offset + batch_size]
                        tensors = []
                        for it in chunk:
                            raw = zf.read(it["path"])
                            with Image.open(io.BytesIO(raw)) as img:
                                tensors.append(encoder.transform(img.convert("RGB")))
                        _, last, proj = encoder.encoder(torch.stack(tensors))
                        joined = torch.cat([last[:, 0], proj[:, 0]], dim=1)
                        out = (
                            torch.nn.functional.normalize(joined)
                            .cpu()
                            .numpy()
                            .astype(np.float32)
                        )
                        for it, v in zip(chunk, out, strict=True):
                            vecs[it["index"]] = v
                        done += len(chunk)
                        peak_rss = max(peak_rss, proc.memory_info().rss / (1024 * 1024))
                        if done % 400 == 0 or done == n:
                            elapsed = time.perf_counter() - t1
                            print(
                                f"[{model_key}] {done}/{n} ({elapsed:.1f}s, {done / max(elapsed, 1e-6):.2f} img/s, rss={peak_rss:.0f} MiB)",
                                flush=True,
                            )
        enc_s = time.perf_counter() - t1

        assert np.isfinite(vecs).all()
        norms = np.linalg.norm(vecs, axis=1)
        assert np.allclose(norms, 1.0, atol=1e-4)
        np.save(out_npy, vecs)
        meta = {
            "model_key": model_key,
            "model_id": registry.fingerprint(cfg),
            "preprocessing": registry.appearance_preprocessing("training" in cfg),
            "count": n,
            "dimensions": 1280,
            "batch_size": batch_size,
            "load_s": round(load_s, 3),
            "encode_s": round(enc_s, 3),
            "ms_per_crop": round(enc_s * 1000.0 / n, 2),
            "crops_per_sec": round(n / enc_s, 2),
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
    vecs: np.ndarray, items: list[dict], policy, tag: str
) -> tuple[dict, list[dict]]:
    sys.path.insert(0, str(REPO_ROOT))
    from app.association.policy import classify_confidence, score_from_cosine
    from app.reid.metrics import retrieval

    queries = [it for it in items if it["role"] == "query"]
    gallery = [it for it in items if it["role"] == "gallery"]
    absent_q = [it for it in items if it["role"] == "absent_query"]

    q_vecs = vecs[[it["index"] for it in queries]]
    g_vecs = vecs[[it["index"] for it in gallery]]
    a_vecs = vecs[[it["index"] for it in absent_q]]

    sim = q_vecs @ g_vecs.T
    sim_abs = a_vecs @ g_vecs.T

    q_tup = [(it["index"], it["pid"], it["camera"], it["path"]) for it in queries]
    g_tup = [(it["index"], it["pid"], it["camera"], it["path"]) for it in gallery]
    base = retrieval(sim, q_tup, g_tup)

    # Pre-index gallery positions by camera for TRUE destination-camera pair scoring
    g_by_cam: dict[int, list[int]] = defaultdict(list)
    for gi, g in enumerate(gallery):
        g_by_cam[g["camera"]].append(gi)

    per_query = []
    cmc = np.zeros(20, dtype=np.float64)
    rr_list = []
    cam_stats: dict[int, list[tuple[int, float]]] = defaultdict(list)
    pair_stats: dict[str, list[tuple[int, float, int]]] = defaultdict(list)
    pid_stats: dict[int, list[tuple[int, float]]] = defaultdict(list)

    op_tiers = Counter()
    or_tiers = Counter()
    op_tp = op_fp = op_fn = 0
    or_tp = or_fp = or_fn = 0
    same_pid_ru_suppressed = 0
    high_score_candidates = 0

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
                cmc[k] += 1.0
        cam_stats[q["camera"]].append((r1, ap))
        pid_stats[q["pid"]].append((r1, ap))

        # True destination-camera pair evaluation (gallery restricted strictly to dst_cam!)
        pos_cams = sorted(
            {gallery[gi]["camera"] for gi in elig if gallery[gi]["pid"] == q["pid"]}
        )
        for dst in pos_cams:
            dst_gis = g_by_cam[dst]
            dst_scores = row[dst_gis]
            dst_order = np.argsort(-dst_scores, kind="stable")
            dst_hits = [gallery[dst_gis[d]]["pid"] == q["pid"] for d in dst_order]
            dpos = np.flatnonzero(dst_hits) + 1
            dr1 = int(dpos[0] == 1)
            dap = float(np.mean(np.arange(1, len(dpos) + 1) / dpos))
            pair_stats[f"{q['camera']}->{dst}"].append((dr1, dap, len(dst_gis)))

        # B. OPERATIONAL confidence policy (raw rank-2 ONLY — zero GT IDs!)
        top1_gi = elig[0]
        top1_pid = gallery[top1_gi]["pid"]
        top1_score = score_from_cosine(float(row[top1_gi]))
        top1_ok = top1_pid == q["pid"]
        op_ru = score_from_cosine(float(row[elig[1]])) if len(elig) > 1 else None
        op_conf = classify_confidence(policy, top1_score, runner_up_score=op_ru)
        op_tiers[op_conf["tier"]] += 1
        if op_conf["tier"] == "high":
            if top1_ok:
                op_tp += 1
            else:
                op_fp += 1
        else:
            op_fn += 1

        # Track whether raw rank-2 was actually the SAME identity suppressing margin
        if top1_score >= policy.min_score:
            high_score_candidates += 1
            if (
                op_conf["reason"] == "ambiguous_runner_up"
                and gallery[elig[1]]["pid"] == top1_pid
            ):
                same_pid_ru_suppressed += 1

        # C. ORACLE identity-aware diagnostic (explicitly non-operational!)
        or_ru = None
        for gi in elig[1:]:
            if gallery[gi]["pid"] != top1_pid:
                or_ru = score_from_cosine(float(row[gi]))
                break
        or_conf = classify_confidence(policy, top1_score, runner_up_score=or_ru)
        or_tiers[or_conf["tier"]] += 1
        if or_conf["tier"] == "high":
            if top1_ok:
                or_tp += 1
            else:
                or_fp += 1
        else:
            or_fn += 1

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
                "top1_score": round(top1_score, 6),
                "top1_correct": top1_ok,
                "op_tier": op_conf["tier"],
                "op_reason": op_conf["reason"],
                "oracle_tier": or_conf["tier"],
            }
        )

    n_q = len(queries)

    def _prf(tp: int, fp: int, fn: int, tiers: Counter) -> dict:
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / n_q
        return {
            "tp": tp,
            "fp_wrong_accept": fp,
            "rejected_or_review": fn,
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "wrong_accept_rate": round(fp / n_q, 6),
            "false_rejection_rate": round(fn / n_q, 6),
            "high_coverage": round(tiers["high"] / n_q, 6),
            "review_coverage": round(tiers["medium"] / n_q, 6),
            "low_coverage": round(tiers["low"] / n_q, 6),
            "tier_counts": dict(tiers),
        }

    # Simulated open-set absent-person evaluation (OPERATIONAL raw rank-2 policy only!)
    abs_tiers = Counter()
    abs_high_pids: set[int] = set()
    for ai, a in enumerate(absent_q):
        row = sim_abs[ai]
        order = np.argsort(-row, kind="stable")
        elig = [gi for gi in order if gallery[gi]["camera"] != a["camera"]]
        top1_s = score_from_cosine(float(row[elig[0]]))
        ru_s = score_from_cosine(float(row[elig[1]])) if len(elig) > 1 else None
        conf = classify_confidence(policy, top1_s, runner_up_score=ru_s)
        abs_tiers[conf["tier"]] += 1
        if conf["tier"] == "high":
            abs_high_pids.add(a["pid"])
    n_abs = len(absent_q)
    n_abs_pids = len({a["pid"] for a in absent_q})
    abs_fa = abs_tiers["high"]

    return {
        "tag": tag,
        "rank_1": base["rank_1"],
        "rank_5": base["rank_5"],
        "rank_10": base["rank_10"],
        "mAP": base["mAP"],
        "mrr": float(np.mean(rr_list)),
        "cmc_1_20": [round(float(v / n_q), 6) for v in cmc],
        "queries": n_q,
        "gallery_total": len(gallery),
        "gallery_closed": sum(1 for g in gallery if g["subset"] == "closed"),
        "gallery_distractors": sum(1 for g in gallery if g["subset"] == "distractor"),
        "identities": len(pid_stats),
        "policy_identity": policy.identity,
        "policy_auto_link_enabled": policy.auto_link_enabled,
        "operational_policy": {
            **_prf(op_tp, op_fp, op_fn, op_tiers),
            "high_score_candidates": high_score_candidates,
            "same_pid_runner_up_suppressed": same_pid_ru_suppressed,
            "same_pid_suppression_rate": round(
                same_pid_ru_suppressed / high_score_candidates, 6
            )
            if high_score_candidates
            else 0.0,
        },
        "oracle_id_aware_diagnostic": _prf(or_tp, or_fp, or_fn, or_tiers),
        "open_set_simulated": {
            "absent_queries": n_abs,
            "absent_identities": n_abs_pids,
            "false_accepts_high": abs_fa,
            "far": round(abs_fa / n_abs, 6),
            "far_wilson_ci95": wilson_ci(abs_fa, n_abs),
            "correct_reject_rate": round((n_abs - abs_fa) / n_abs, 6),
            "review_rate": round(abs_tiers["medium"] / n_abs, 6),
            "low_reject_rate": round(abs_tiers["low"] / n_abs, 6),
            "absent_identities_false_accepted": len(abs_high_pids),
            "tier_counts": dict(abs_tiers),
        },
        "per_camera": {
            str(cam): {
                "queries": len(vals),
                "rank_1": round(float(np.mean([v[0] for v in vals])), 6),
                "mAP": round(float(np.mean([v[1] for v in vals])), 6),
            }
            for cam, vals in sorted(cam_stats.items())
        },
        "per_camera_pair_dst_only": {
            k: {
                "queries": len(vals),
                "dst_gallery_size": vals[0][2],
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
    }, per_query


def identity_bootstrap(
    pq_fr: list[dict], pq_e5: list[dict], n_boot: int = 10_000, seed: int = 42
) -> dict:
    rng = np.random.default_rng(seed)
    by_pid: dict[int, list[int]] = defaultdict(list)
    for i, r in enumerate(pq_fr):
        by_pid[r["pid"]].append(i)
    pids = sorted(by_pid)
    n_pids = len(pids)
    fr_arr = np.array(
        [[r["r1"], r["r5"], r["r10"], r["ap"], r["rr"]] for r in pq_fr],
        dtype=np.float64,
    )
    e5_arr = np.array(
        [[r["r1"], r["r5"], r["r10"], r["ap"], r["rr"]] for r in pq_e5],
        dtype=np.float64,
    )
    cnts = np.array([len(by_pid[p]) for p in pids], dtype=np.float64)
    fr_s = np.array([fr_arr[by_pid[p]].sum(axis=0) for p in pids], dtype=np.float64)
    e5_s = np.array([e5_arr[by_pid[p]].sum(axis=0) for p in pids], dtype=np.float64)
    idx = rng.integers(0, n_pids, size=(n_boot, n_pids))
    w = cnts[idx].sum(axis=1, keepdims=True)
    fb = fr_s[idx].sum(axis=1) / w
    eb = e5_s[idx].sum(axis=1) / w
    db = eb - fb
    out: dict = {"n_boot": n_boot, "seed": seed, "n_identities": n_pids}
    for j, name in enumerate(("rank_1", "rank_5", "rank_10", "mAP", "mrr")):
        out[name] = {
            "frozen_ci95": [
                round(float(np.percentile(fb[:, j], 2.5)), 6),
                round(float(np.percentile(fb[:, j], 97.5)), 6),
            ],
            "epoch5_ci95": [
                round(float(np.percentile(eb[:, j], 2.5)), 6),
                round(float(np.percentile(eb[:, j], 97.5)), 6),
            ],
            "diff_ci95": [
                round(float(np.percentile(db[:, j], 2.5)), 6),
                round(float(np.percentile(db[:, j], 97.5)), 6),
            ],
        }
    return out


def analyze_all() -> None:
    sys.path.insert(0, str(REPO_ROOT))
    from app.association.policy import frozen_default_policy, load_policy

    manifest = json.loads((OUT_DIR / "manifest.json").read_text(encoding="utf-8"))
    items = manifest["items"]
    fr_vecs = np.load(OUT_DIR / "embeddings_frozen.npy")
    e5_vecs = np.load(OUT_DIR / "embeddings_epoch5.npy")
    fr_meta = json.loads((OUT_DIR / "meta_frozen.json").read_text(encoding="utf-8"))
    e5_meta = json.loads((OUT_DIR / "meta_epoch5.json").read_text(encoding="utf-8"))

    fr_pol = frozen_default_policy(FROZEN_ID)
    e5_pol = load_policy(POLICY_YAML, EPOCH5_ID)
    fr_sum, pq_fr = score_model(fr_vecs, items, fr_pol, "frozen")
    e5_sum, pq_e5 = score_model(e5_vecs, items, e5_pol, "epoch5")

    corrected = sum(
        1 for f, e in zip(pq_fr, pq_e5, strict=True) if f["r1"] == 0 and e["r1"] == 1
    )
    regressed = sum(
        1 for f, e in zip(pq_fr, pq_e5, strict=True) if f["r1"] == 1 and e["r1"] == 0
    )
    both_ok = sum(
        1 for f, e in zip(pq_fr, pq_e5, strict=True) if f["r1"] == 1 and e["r1"] == 1
    )
    both_wrong = sum(
        1 for f, e in zip(pq_fr, pq_e5, strict=True) if f["r1"] == 0 and e["r1"] == 0
    )

    wtl_r1 = {"wins": 0, "ties": 0, "losses": 0}
    wtl_map = {"wins": 0, "ties": 0, "losses": 0}
    for pid in sorted(fr_sum["per_identity"]):
        for m, box in (("rank_1", wtl_r1), ("mAP", wtl_map)):
            if e5_sum["per_identity"][pid][m] > fr_sum["per_identity"][pid][m] + 1e-9:
                box["wins"] += 1
            elif e5_sum["per_identity"][pid][m] < fr_sum["per_identity"][pid][m] - 1e-9:
                box["losses"] += 1
            else:
                box["ties"] += 1

    boot = identity_bootstrap(pq_fr, pq_e5)
    paired = {
        "corrected_by_epoch5": corrected,
        "regressed_by_epoch5": regressed,
        "correct_both": both_ok,
        "incorrect_both": both_wrong,
        "per_identity_wtl_rank1": wtl_r1,
        "per_identity_wtl_mAP": wtl_map,
    }
    worst_pairs = sorted(
        [
            {"pair": k, **v}
            for k, v in e5_sum["per_camera_pair_dst_only"].items()
            if v["queries"] >= 5
        ],
        key=lambda x: (x["rank_1"], x["mAP"]),
    )[:15]
    (OUT_DIR / "rankings_frozen.json").write_text(
        json.dumps(pq_fr, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "rankings_epoch5.json").write_text(
        json.dumps(pq_e5, indent=2) + "\n", encoding="utf-8"
    )
    (OUT_DIR / "failure_cases.json").write_text(
        json.dumps(
            {
                "worst_epoch5_pairs_dst_only": worst_pairs,
                "regressed_queries": [
                    e
                    for f, e in zip(pq_fr, pq_e5, strict=True)
                    if f["r1"] == 1 and e["r1"] == 0
                ][:50],
                "epoch5_op_wrong_high": [
                    e for e in pq_e5 if e["op_tier"] == "high" and not e["top1_correct"]
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    metrics = {
        "schema": "epoch5-phase6b-seq2-v1",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "frozen": fr_sum,
        "epoch5": e5_sum,
        "frozen_runtime": fr_meta,
        "epoch5_runtime": e5_meta,
        "paired": paired,
        "bootstrap": boot,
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
                "op_frozen": fr_sum["operational_policy"],
                "op_epoch5": e5_sum["operational_policy"],
                "open_set_epoch5": e5_sum["open_set_simulated"],
                "bootstrap_r1": boot["rank_1"],
                "bootstrap_mAP": boot["mAP"],
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["audit", "encode", "analyze"], required=True)
    parser.add_argument("--model", choices=["frozen", "epoch5"], default=None)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    if args.mode == "audit":
        hashes = verify_locked_hashes()
        audit, _ = build_subset()
        lock = {
            "timestamp_utc": datetime.now(UTC).isoformat(),
            "git_head": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True
            ).strip(),
            "hashes": hashes,
            "seed": SEED,
            "audit_pass": audit["audit_pass"],
        }
        (OUT_DIR / "protocol_lock.json").write_text(
            json.dumps(lock, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(audit, indent=2))
        if not audit["audit_pass"]:
            raise SystemExit("STOPPING: Sequence 2 subset audit FAILED")
    elif args.mode == "encode":
        assert args.model in {"frozen", "epoch5"}
        encode_from_zips(
            args.model,
            OUT_DIR / f"embeddings_{args.model}.npy",
            OUT_DIR / f"meta_{args.model}.json",
            args.batch_size,
        )
    else:
        analyze_all()


if __name__ == "__main__":
    main()
