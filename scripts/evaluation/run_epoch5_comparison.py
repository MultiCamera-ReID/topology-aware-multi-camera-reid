"""Controlled A/B encoder runner for Phase 4 using identical frozen crops.

Uses the repository's own registry.build / encoder.encode / search.descriptor
path for both control (base) and candidate (epoch 5), supports resumable
per-camera checkpointing, and measures load time, latency, throughput, RAM,
and storage per track.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import psutil
import yaml
from app.reid import registry
from app.reid.search import descriptor


def resolve_model(cfg: dict, role: str) -> tuple[str, dict, str]:
    store_path = Path(cfg["sources"]["registry_store"])
    orig_store = registry.STORE
    try:
        registry.STORE = store_path
        spec = cfg["models"][role]
        env_value = spec["env_value"]
        if env_value == "base":
            model_cfg = registry.verified_model(None)
        else:
            model_cfg = registry.verified_model(env_value)
        model_id = registry.fingerprint(model_cfg)
        prep = registry.appearance_preprocessing("training" in model_cfg)
        return model_id, model_cfg, prep
    finally:
        registry.STORE = orig_store


def build_encoder(cfg: dict, model_cfg: dict, device: str):
    store_path = Path(cfg["sources"]["registry_store"])
    ref_path = Path(cfg["sources"]["clip_reference"])
    models_root = Path(cfg["sources"]["models_root"])
    orig_store = registry.STORE
    try:
        registry.STORE = store_path
        return registry.build(
            model_cfg, reference=ref_path, models=models_root, device=device
        )
    finally:
        registry.STORE = orig_store


def run_model_on_scope(
    cfg: dict,
    fixture: dict,
    role: str,
    scope_name: str,
    *,
    resume: bool = True,
    reuse_from: Path | None = None,
) -> dict:
    import torch

    torch.set_num_threads(int(cfg["inference"].get("threads", 4)))
    device = cfg["inference"].get("device", "cpu")
    batch_size = int(cfg["inference"].get("batch_size", 16))
    output_dir = Path(cfg["output_dir"])
    emb_dir = output_dir / "embeddings" / scope_name
    emb_dir.mkdir(parents=True, exist_ok=True)
    cache_dir = emb_dir / f"{role}_parts"
    cache_dir.mkdir(parents=True, exist_ok=True)

    out_npz = emb_dir / f"{role}.npz"
    out_meta = emb_dir / f"{role}_perf.json"

    model_id, model_cfg, preprocessing = resolve_model(cfg, role)
    expected_dim = int(cfg["models"][role]["embedding_dimension"])
    fixture_model_id = fixture["models"][role]["registry_id"]
    if model_id != fixture_model_id:
        raise ValueError(
            f"Model ID mismatch for {role}: got {model_id}, "
            f"fixture expects {fixture_model_id}"
        )

    proc = psutil.Process(os.getpid())
    baseline_rss = proc.memory_info().rss
    peak_rss = baseline_rss

    # Optional seed from a previously computed model NPZ (e.g. pilot_2cam).
    reused_crop_vecs: dict[str, np.ndarray] = {}
    if reuse_from is not None and reuse_from.is_file():
        with np.load(reuse_from, allow_pickle=False) as prev:
            prev_meta = json.loads(str(prev["metadata"].item()))
            if (
                prev_meta.get("model_id") == model_id
                and prev_meta.get("preprocessing") == preprocessing
            ):
                for rel, vec in zip(
                    prev["crop_paths"].tolist(), prev["crop_vectors"], strict=True
                ):
                    reused_crop_vecs[rel] = vec.astype(np.float32)

    # Group crops by camera for incremental checkpointing.
    crops_by_cam: dict[int, list[dict]] = defaultdict(list)
    for rec in fixture["crops"]:
        crops_by_cam[int(rec["camera"])].append(rec)

    pending_cams = []
    cam_vecs: dict[str, np.ndarray] = {}
    cam_timings: list[dict] = []

    for cam in sorted(crops_by_cam):
        part_path = cache_dir / f"cam_{cam}.npz"
        recs = crops_by_cam[cam]
        rel_list = [r["rel_path"] for r in recs]
        if resume and part_path.is_file():
            with np.load(part_path, allow_pickle=False) as part:
                saved_meta = json.loads(str(part["metadata"].item()))
                if (
                    saved_meta.get("model_id") == model_id
                    and saved_meta.get("crop_paths") == rel_list
                ):
                    for rel, vec in zip(rel_list, part["vectors"], strict=True):
                        cam_vecs[rel] = vec.astype(np.float32)
                    cam_timings.append(saved_meta["timing"])
                    print(
                        f"[{scope_name}/{role}] cam_{cam}: "
                        f"loaded checkpoint ({len(rel_list)} crops)",
                        flush=True,
                    )
                    continue
        if (
            resume
            and reused_crop_vecs
            and all(rel in reused_crop_vecs for rel in rel_list)
        ):
            vecs = np.stack([reused_crop_vecs[rel] for rel in rel_list])
            timing = {
                "camera": cam,
                "crops": len(rel_list),
                "seconds": 0.0,
                "reused_from": str(reuse_from),
            }
            np.savez(
                part_path,
                vectors=vecs,
                metadata=np.array(
                    json.dumps(
                        {"model_id": model_id, "crop_paths": rel_list, "timing": timing}
                    )
                ),
            )
            for rel, vec in zip(rel_list, vecs, strict=True):
                cam_vecs[rel] = vec
            cam_timings.append(timing)
            print(
                f"[{scope_name}/{role}] cam_{cam}: "
                f"reused {len(rel_list)} crops from {reuse_from.name}",
                flush=True,
            )
            continue
        pending_cams.append(cam)

    load_seconds = 0.0
    if pending_cams:
        t0 = time.perf_counter()
        encoder = build_encoder(cfg, model_cfg, device=device)
        load_seconds = time.perf_counter() - t0
        peak_rss = max(peak_rss, proc.memory_info().rss)
        print(
            f"[{scope_name}/{role}] loaded {model_id[:12]} in "
            f"{load_seconds:.2f}s (RSS={peak_rss / 1e6:.1f} MB)",
            flush=True,
        )
        for cam in pending_cams:
            recs = crops_by_cam[cam]
            rel_list = [r["rel_path"] for r in recs]
            paths = [Path(r["abs_path"]) for r in recs]
            cpu_t0 = proc.cpu_times()
            wall_t0 = time.perf_counter()
            vecs = encoder.encode(paths, batch_size=batch_size).astype(np.float32)
            wall_dt = time.perf_counter() - wall_t0
            cpu_t1 = proc.cpu_times()
            cpu_dt = (cpu_t1.user - cpu_t0.user) + (cpu_t1.system - cpu_t0.system)
            rss_now = proc.memory_info().rss
            peak_rss = max(peak_rss, rss_now)

            if vecs.shape != (len(paths), expected_dim) or not np.isfinite(vecs).all():
                raise ValueError(f"Invalid embedding matrix for {role} cam_{cam}")
            norms = np.linalg.norm(vecs, axis=1)
            if not np.allclose(norms, 1.0, atol=1e-4):
                raise ValueError(f"Non-unit embeddings for {role} cam_{cam}")

            timing = {
                "camera": cam,
                "crops": len(paths),
                "wall_seconds": round(wall_dt, 4),
                "cpu_seconds": round(cpu_dt, 4),
                "ms_per_crop": round((wall_dt / len(paths)) * 1000.0, 3),
                "embeddings_per_second": round(len(paths) / wall_dt, 3),
                "rss_mib": round(rss_now / (1024 * 1024), 2),
            }
            np.savez(
                cache_dir / f"cam_{cam}.npz",
                vectors=vecs,
                metadata=np.array(
                    json.dumps(
                        {"model_id": model_id, "crop_paths": rel_list, "timing": timing}
                    )
                ),
            )
            for rel, vec in zip(rel_list, vecs, strict=True):
                cam_vecs[rel] = vec
            cam_timings.append(timing)
            print(
                f"[{scope_name}/{role}] cam_{cam}: "
                f"{len(paths)} crops in {wall_dt:.2f}s "
                f"({timing['ms_per_crop']:.1f} ms/crop, "
                f"{timing['embeddings_per_second']:.2f} emb/s, "
                f"RSS={timing['rss_mib']:.1f} MiB)",
                flush=True,
            )
        del encoder
        import gc

        gc.collect()

    # Pool crop embeddings into track descriptors using app.reid.search.descriptor.
    ordered_crops = [r["rel_path"] for r in fixture["crops"]]
    crop_matrix = np.stack([cam_vecs[rel] for rel in ordered_crops]).astype(np.float32)

    track_keys = []
    track_vecs = []
    for t in fixture["tracks"]:
        vecs = np.stack([cam_vecs[rel] for rel in t["crop_paths"]])
        track_keys.append(t["key"])
        track_vecs.append(descriptor(vecs))
    track_matrix = np.stack(track_vecs).astype(np.float32)

    if not np.allclose(np.linalg.norm(track_matrix, axis=1), 1.0, atol=1e-4):
        raise ValueError("Pooled track descriptors are not unit normalized")

    # Cross-check control vectors against historical phase51_full/descriptors.npz.
    parity_check = None
    if role == "control":
        ref_npz = Path(fixture["source_run"]) / "descriptors.npz"
        if ref_npz.is_file():
            with np.load(ref_npz, allow_pickle=False) as ref:
                ref_map = {
                    k: v.astype(np.float32)
                    for k, v in zip(ref["keys"].tolist(), ref["vectors"], strict=True)
                }
            shared = [(i, k) for i, k in enumerate(track_keys) if k in ref_map]
            if shared:
                diffs = [
                    float(np.max(np.abs(track_matrix[i] - ref_map[k])))
                    for i, k in shared
                ]
                cosines = [
                    float(np.clip(track_matrix[i] @ ref_map[k], -1.0, 1.0))
                    for i, k in shared
                ]
                parity_check = {
                    "reference": str(ref_npz),
                    "matched_tracks": len(shared),
                    "max_abs_diff": max(diffs),
                    "min_cosine": min(cosines),
                    "mean_cosine": float(np.mean(cosines)),
                }

    # Aggregate performance metrics (only over freshly encoded cameras if any).
    fresh = [t for t in cam_timings if "wall_seconds" in t]
    total_fresh_crops = sum(t["crops"] for t in fresh)
    total_fresh_wall = sum(t["wall_seconds"] for t in fresh)
    total_fresh_cpu = sum(t["cpu_seconds"] for t in fresh)

    gpu_available = bool(torch.cuda.is_available())
    meta = {
        "schema": "epoch5-phase4-embeddings-v1",
        "scope": scope_name,
        "role": role,
        "label": cfg["models"][role]["label"],
        "model_id": model_id,
        "preprocessing": preprocessing,
        "embedding_dimension": expected_dim,
        "crops_manifest_sha256": fixture["crops_manifest_sha256"],
        "tracks": len(track_keys),
        "crops": len(ordered_crops),
        "device": device,
        "gpu_available": gpu_available,
        "gpu_vram_bytes": None,
        "batch_size": batch_size,
        "threads": int(cfg["inference"].get("threads", 4)),
        "torch": str(torch.__version__),
        "load_seconds": round(load_seconds, 4),
        "fresh_crops_encoded": total_fresh_crops,
        "fresh_wall_seconds": round(total_fresh_wall, 4),
        "fresh_cpu_seconds": round(total_fresh_cpu, 4),
        "avg_ms_per_crop": (
            round((total_fresh_wall / total_fresh_crops) * 1000.0, 3)
            if total_fresh_crops
            else None
        ),
        "embeddings_per_second": (
            round(total_fresh_crops / total_fresh_wall, 3)
            if total_fresh_wall > 0
            else None
        ),
        "avg_cpu_utilization_pct": (
            round((total_fresh_cpu / total_fresh_wall) * 100.0, 1)
            if total_fresh_wall > 0
            else None
        ),
        "baseline_rss_mib": round(baseline_rss / (1024 * 1024), 2),
        "peak_rss_mib": round(peak_rss / (1024 * 1024), 2),
        "per_camera_timings": cam_timings,
        "phase51_parity": parity_check,
    }

    np.savez(
        out_npz,
        track_keys=np.array(track_keys),
        track_vectors=track_matrix,
        crop_paths=np.array(ordered_crops),
        crop_vectors=crop_matrix,
        metadata=np.array(json.dumps(meta)),
    )
    npz_bytes = out_npz.stat().st_size
    # Raw pgvector storage estimate: 1280 * 4 bytes = 5120 bytes + ~8 bytes header.
    pgvector_bytes_per_track = expected_dim * 4 + 8
    meta["artifact_bytes"] = npz_bytes
    meta["artifact_bytes_per_track"] = round(npz_bytes / len(track_keys), 1)
    meta["pgvector_raw_bytes_per_track"] = pgvector_bytes_per_track
    out_meta.write_text(
        json.dumps(meta, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"[{scope_name}/{role}] saved {out_npz} ({npz_bytes / 1e6:.2f} MB)", flush=True
    )
    if parity_check:
        print(f"[{scope_name}/{role}] phase51 parity: {parity_check}", flush=True)
    return meta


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
    parser.add_argument(
        "--models",
        nargs="+",
        default=["control", "candidate"],
        choices=["control", "candidate"],
    )
    parser.add_argument("--no-resume", action="store_true")
    parser.add_argument(
        "--reuse-scope",
        choices=["pilot_2cam"],
        default=None,
        help="Reuse already-encoded camera embeddings from a smaller scope.",
    )
    args = parser.parse_args()

    cfg = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    output_dir = Path(cfg["output_dir"])
    fixture_path = output_dir / "fixtures" / f"{args.scope}.json"
    if not fixture_path.is_file():
        raise FileNotFoundError(
            f"Fixture missing: {fixture_path}. Run prepare_epoch5_pilot.py first."
        )
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))

    # Verify both models resolve to identical track and crop lists.
    results = {}
    for role in args.models:
        reuse_from = (
            output_dir / "embeddings" / args.reuse_scope / f"{role}.npz"
            if args.reuse_scope
            else None
        )
        results[role] = run_model_on_scope(
            cfg,
            fixture,
            role,
            args.scope,
            resume=not args.no_resume,
            reuse_from=reuse_from,
        )

    # Guardrail: explicitly confirm zero cross-model contamination if both ran.
    if {"control", "candidate"} <= set(results):
        c_meta, k_meta = results["control"], results["candidate"]
        if c_meta["model_id"] == k_meta["model_id"]:
            raise RuntimeError("Control and candidate resolved to the same model ID!")
        if c_meta["crops_manifest_sha256"] != k_meta["crops_manifest_sha256"]:
            raise RuntimeError("Crop manifests differ between models!")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
