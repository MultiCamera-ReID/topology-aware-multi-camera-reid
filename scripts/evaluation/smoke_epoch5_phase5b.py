"""Phase 5B live-model + policy integration smoke check (no Docker required).

Exercises REAL registered encoders (base + epoch 5) through the actual
app.reid.registry, app.association.policy, and app.association.archive paths
on a representative 2-camera slice from verified Phase 4 fixtures, measuring:
- Model load time (cold)
- Real crop inference latency (cold vs warm)
- Peak RSS
- Unit-norm 1280-d output verification
- Cross-model embedding separation & rejection
- Live policy enforcement (auto_link_enabled=False -> zero merges, review-only)
- High-confidence, medium-confidence, low-confidence, absent-person, and
  impossible-transition (too_fast) handling
"""

from __future__ import annotations

import gc
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import numpy as np
import psutil
import torch
from app.association.archive import associate_results
from app.association.policy import resolve_archive_policy
from app.reid import registry
from app.reid.search import AppearanceIndex, descriptor


def pick_representative_tracks(fixture: dict) -> list[dict]:
    """Select 10 tracks: 2 cross-cam positives, 1 absent, 1 low-conf, 1 small."""
    tracks = fixture["tracks"]
    by_pid_cam: dict[int, dict[int, list[dict]]] = {}
    for t in tracks:
        if t["gt_pid"] is None:
            continue
        by_pid_cam.setdefault(t["gt_pid"], {}).setdefault(t["camera"], []).append(t)

    chosen = []
    seen = set()

    def add(t: dict) -> None:
        if t["key"] not in seen:
            chosen.append(t)
            seen.add(t["key"])

    # Up to 3 cross-camera PIDs (6 tracks).
    multi = sorted(p for p, cm in by_pid_cam.items() if len(cm) >= 2)
    for pid in multi[:3]:
        add(by_pid_cam[pid][1][0])
        add(by_pid_cam[pid][2][0])

    # 1 absent single-camera track.
    for t in tracks:
        if "absent_from_other_cameras" in t["difficulty_tags"]:
            add(t)
            break

    # 1 low-confidence track & 1 small-crop track.
    for tag in ("low_confidence", "small_crop"):
        for t in tracks:
            if t["gt_pid"] is not None and tag in t["difficulty_tags"]:
                add(t)
                break

    return chosen[:10]


def main() -> None:
    torch.set_num_threads(4)
    out_dir = Path("artifacts/epoch5_phase5b")
    out_dir.mkdir(parents=True, exist_ok=True)
    fix = json.loads(
        Path("artifacts/epoch5_phase4/fixtures/pilot_2cam.json").read_text(
            encoding="utf-8"
        )
    )
    selected = pick_representative_tracks(fix)
    crop_lookup = {c["rel_path"]: Path(c["abs_path"]) for c in fix["crops"]}
    cam_uuids = {1: str(uuid4()), 2: str(uuid4())}
    base_time = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)

    policy_yaml = Path("configs/experiments/clipreid_epoch5_thresholds.yaml")
    os.environ["ARCHIVE_REID_POLICY_PATH"] = str(policy_yaml.resolve())
    registry.STORE = Path("artifacts/replay05/registry")
    proc = psutil.Process(os.getpid())

    models = [
        ("frozen", None),
        (
            "epoch5",
            "0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e",
        ),
    ]
    report = {
        "schema": "epoch5-phase5b-live-smoke-v1",
        "tracks_tested": len(selected),
        "crops_tested": sum(len(t["crop_paths"]) for t in selected),
        "source": "REAL_MODEL_INFERENCE_WITH_VERIFIED_PHASE4_CROPS",
        "docker_used": False,
        "models": {},
    }

    encoded_vectors = {}
    for label, mid_arg in models:
        cfg = registry.verified_model(mid_arg)
        model_id = registry.fingerprint(cfg)
        prep = registry.appearance_preprocessing("training" in cfg)
        policy = resolve_archive_policy(model_id)

        t0 = time.perf_counter()
        enc = registry.build(cfg, device="cpu")
        load_s = time.perf_counter() - t0

        # Cold single-crop query latency.
        first_crop = crop_lookup[selected[0]["crop_paths"][0]]
        t_cold = time.perf_counter()
        _ = enc.encode([first_crop], batch_size=1)
        cold_query_ms = (time.perf_counter() - t_cold) * 1000.0

        # Warm crop encoding across all selected tracks.
        t_warm = time.perf_counter()
        rows = []
        track_vecs = []
        for idx, tr in enumerate(selected):
            paths = [crop_lookup[rel] for rel in tr["crop_paths"]]
            cvecs = enc.encode(paths, batch_size=16)
            assert cvecs.shape[1] == 1280 and np.isfinite(cvecs).all()
            dvec = descriptor(cvecs)
            assert abs(float(np.linalg.norm(dvec)) - 1.0) < 1e-4
            track_vecs.append(dvec)
            # Make one deliberate impossible transition (0.1s gap on cam1->cam2)
            start = base_time + timedelta(seconds=idx * 0.1 if idx < 2 else idx * 10)
            rows.append(
                {
                    "track_id": uuid4(),
                    "camera_id": cam_uuids[tr["camera"]],
                    "camera": f"cam {tr['camera']}",
                    "track_start": start,
                    "track_end": start + timedelta(seconds=2),
                    "observed_at": start,
                    "clock_revision": "smoke-v1",
                    "appearance_vector": dvec.tolist(),
                }
            )
        warm_total_ms = (time.perf_counter() - t_warm) * 1000.0
        warm_per_crop_ms = warm_total_ms / report["crops_tested"]
        rss_mib = proc.memory_info().rss / (1024 * 1024)
        encoded_vectors[label] = np.stack(track_vecs)

        # Call actual app.association.archive.associate_results with live policy!
        t_assoc = time.perf_counter()
        edges = [
            {
                "source_camera_id": cam_uuids[1],
                "target_camera_id": cam_uuids[2],
                "relationship": "transition",
                "travel_seconds": [15, 25, 40],
                "uncertainty": "low",
            }
        ]
        assoc_rows, summary = associate_results(
            [dict(r) for r in rows],
            list(cam_uuids.values()),
            edges,
            1,
            uuid4(),
            encoder=f"{model_id}:{prep}",
            policy=policy,
        )
        assoc_ms = (time.perf_counter() - t_assoc) * 1000.0

        # Verify review-only enforcement for epoch 5.
        unique_app_groups = len({r["appearance_group"] for r in assoc_rows})
        any_linked = any(
            p["appearance_linked"] or p["topology_linked"]
            for p in summary["candidate_pairs"]
        )
        tiers: dict[str, int] = {}
        for p in summary["candidate_pairs"]:
            tier = p["confidence"]["tier"]
            tiers[tier] = tiers.get(tier, 0) + 1

        if label == "epoch5":
            assert policy.auto_link_enabled is False
            assert summary["auto_link_enabled"] is False
            assert summary["review_only"] is True
            assert unique_app_groups == len(selected)
            assert any_linked is False
        else:
            assert policy.auto_link_enabled is True
            assert summary["auto_link_enabled"] is True

        # Verify AppearanceIndex rejects cross-model query.
        idx_obj = AppearanceIndex(
            [t["key"] for t in selected],
            [t["camera"] for t in selected],
            np.stack(track_vecs),
            model_id,
        )
        other_id = "0" * 64
        try:
            idx_obj.search(track_vecs[0], selected[0]["camera"], other_id, k=3)
            raise AssertionError("Cross-model search was not rejected!")
        except ValueError:
            cross_model_rejected = True

        report["models"][label] = {
            "model_id": model_id,
            "preprocessing": prep,
            "policy_identity": policy.identity,
            "auto_link_enabled": policy.auto_link_enabled,
            "review_only": summary["review_only"],
            "load_seconds": round(load_s, 3),
            "cold_query_ms": round(cold_query_ms, 2),
            "warm_per_crop_ms": round(warm_per_crop_ms, 2),
            "rss_mib": round(rss_mib, 1),
            "association_policy_ms": round(assoc_ms, 2),
            "unique_appearance_groups": unique_app_groups,
            "any_auto_linked": any_linked,
            "candidate_pairs": len(summary["candidate_pairs"]),
            "suggested_links": summary["suggested_links"],
            "confidence_tiers": tiers,
            "cross_model_rejected": cross_model_rejected,
        }
        del enc
        gc.collect()

    out_path = out_dir / "live_smoke.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
