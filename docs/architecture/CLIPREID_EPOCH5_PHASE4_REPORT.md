# CLIP-ReID Epoch 5 — Phase 4 Evaluation Report

**Decision:** `CONDITIONAL GO` (proceed to Phase 5 threshold calibration, rollback rehearsal, and live disposable-PostgreSQL verification; retain `ARCHIVE_REID_MODEL=base` as the application default).

This sanitized report summarizes the controlled Phase 4 A/B comparison on `integration/clipreid-epoch5` (starting from Phase 3 commit `9c7c5e6`). Raw embeddings, per-crop manifests, plots, and fixtures remain private under the gitignored `artifacts/epoch5_phase4/` directory.

## 1. Experiment Setup and Isolation

- **Control (Model A):** `ARCHIVE_REID_MODEL=base` — frozen ViT-B/16 (`cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec`, `clip-reid-frozen-cls-proj-v1`).
- **Candidate (Model B):** `ARCHIVE_REID_MODEL=0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e` — Stage 2 epoch 5 (`clip-reid-stage2-cls-proj-v1`, checkpoint SHA-256 `b6543c4470f29576ad472afe5a2f74085409ea37e2a1d586e143b36417ada0de`, archive SHA-256 `9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb`).
- **Constant components:** YOLOv8s detections (`1280`), ByteTrack tracklets, quality-based crop selection, `256×128` RGB normalization, `1280`-d normalized appearance interface, `512`-d semantic path, camera topology graph (`1265b3623d94880eb2a42eb36e406aa428ab5703bee5e16c3bf6cad49fe73cba`), and `app.association.resolve` defaults (`MIN_SCORE=0.85` / `cos=0.70`, `MARGIN=0.01` / `Δcos=0.02`).
- **Host environment:** Windows 11, 13th Gen Intel Core i5-13500H (12 cores / 16 logical), 15.70 GB RAM, Intel Iris Xe Graphics (CPU-only PyTorch `2.2.2+cpu`), ~8.46 GiB free on `D:`.
- **Docker / PostgreSQL isolation:** A disposable isolated stack (`configs/experiments/compose.epoch5_phase4.yml`) and helper (`scripts/evaluation/epoch5_env.ps1`) were created using project `scout-epoch5-phase4`, dedicated volume `scout_epoch5_phase4_pgdata`, and isolated ports (`15432` Postgres, `18000` base API, `18001` epoch 5 API). Live container execution was not run because the Docker Desktop daemon was stopped and free host RAM (`2.37 GiB`) sat below the predeclared `2.5 GiB` safety floor.
- **Reused verified tracking run:** Sequence 1, cameras 0–7, frames 7800–9599 inclusive (`14,400` frames, `1,939` tracks, `1,308` eligible tracks, `3,660` selected crops). Fresh `pilot_2cam` control embeddings matched the saved `phase51_full/descriptors.npz` across all `241/241` tracks (`max_abs_diff = 2.31e-7`, `mean_cosine = 0.99999998`), confirming exact parity. The `expansion_8cam` control matrix reused those verified `phase51_full` descriptors; candidate embeddings were freshly encoded across all `3,660` crops.

## 2. Leakage and Split-Overlap Audit

MOT ground truth (`IoU ≥ 0.50`, `≥ 3` matched frames, purity `≥ 0.50`) labeled `129/241` tracks in `pilot_2cam` (mean purity `0.9686`) and `613/1,308` tracks in `expansion_8cam` (mean purity `0.9581`).

| Overlap check | `pilot_2cam` (cams 1–2) | `expansion_8cam` (cams 0–7) |
|---|---:|---:|
| Training split (`301` PIDs, frames `5–7660`) | `0` PIDs | `0` PIDs |
| Expanded optional (`1,127` PIDs) | `0` PIDs | `0` PIDs |
| Held-out test (`48` PIDs, frames `9650–11310`) | `0` PIDs (sealed) | `0` PIDs (sealed) |
| Faculty reserved (`10` PIDs, frames `11540–11945`) | `0` PIDs (sealed) | `0` PIDs (sealed) |
| Exact crop SHA-256 vs `development.csv` | `0` matches | `0` matches |
| Validation split (`42` PIDs, frames `7890–9445`) | `21` PIDs | `40` PIDs (`39` cross-cam) |
| Unseen non-split identities | `30` PIDs (`27` cross-cam) | `57` PIDs (`42` cross-cam, `16` absent) |

**Disclosure:** Because checkpoint selection used the validation split, `validation_split_only` rows are NOT independent test evidence. `unseen_non_split_only` identities have zero overlap with training, validation, expanded-optional, held-out, or faculty partitions, though they share the same Sequence 1 environment and camera views.

## 3. Main Comparison Table (`expansion_8cam`, Uncalibrated Production Defaults)

Scope: Sequence 1, cameras 0–7, frames 7800–9599 inclusive (`1,308` gallery tracks including `695` unlabeled distractors; `596` cross-camera queries across `81` PIDs; `17` absent single-camera tracks).

| Metric | Frozen | Epoch 5 | Difference |
|---|---:|---:|---:|
| Rank-1 | 48.66% | 83.56% | +34.90 pp |
| Rank-5 | 62.25% | 91.61% | +29.36 pp |
| Rank-10 | 70.13% | 93.46% | +23.32 pp |
| mAP | 22.17% | 73.67% | +51.50 pp |
| Precision (at `cos=0.70`, `Δcos=0.02`) | 90.41% | 88.10% | -2.32 pp |
| Recall (at `cos=0.70`, `Δcos=0.02`) | 11.19% | 19.04% | +7.85 pp |
| False match rate (absent, `n=17`) | 5.88% (1/17) | 11.76% (2/17) | +5.88 pp |
| Cross-camera wrong-accept rate (`n=596`) | 1.01% (6/596) | 2.18% (13/596) | +1.17 pp |
| Inference latency (64-crop micro-bench) | 161.60 ms/crop | 195.82 ms/crop | +34.22 ms (+21.2%) |
| Search latency (median / p95) | 1.12 / 1.54 ms | 1.21 / 1.94 ms | +0.09 / +0.39 ms |
| Peak RAM (64-crop steady / cold load) | 734.6 / 1146.5 MiB | 730.2 / 1161.1 MiB | -4.4 / +14.5 MiB |
| Storage per track (pgvector raw) | 5,128 B | 5,128 B | 0 B |

*Note on latency:* Full-run per-camera throughput varied with host CPU contention/throttling (`197.3–901.4 ms/crop` across cameras `0–7`, `control` `pilot_2cam` ran under concurrent load). The uncontended 64-crop back-to-back micro-benchmark (`latency_microbench.json`) provides the apples-to-apples comparison (`161.60` vs `195.82 ms/crop`, ratio `1.21×`, within the `1.25×` budget; model load `4.98s` frozen vs `3.16s` epoch 5).

## 4. Two-Camera Pilot (`pilot_2cam`, Cameras 1 & 2)

`241` eligible tracks (`684` crops, `126` cross-camera queries, `48` cross-camera PIDs, `3` absent tracks):

| Metric | Frozen | Epoch 5 | Difference |
|---|---:|---:|---:|
| Rank-1 | 47.62% | 85.71% | +38.10 pp |
| Rank-5 | 70.63% | 94.44% | +23.81 pp |
| Rank-10 | 75.40% | 97.62% | +22.22 pp |
| mAP | 53.03% | 88.28% | +35.25 pp |
| Precision / Recall / F1 (`cos=0.70`) | 73.0% / 23.1% / 0.351 | 90.9% / 76.3% / 0.829 | +17.9 / +53.2 / +0.479 |
| Association F1 (appearance / combined) | 0.198 / 0.309 | 0.564 / 0.581 | +0.366 / +0.272 |
| ROC-AUC / Cohen's d | 0.764 / 0.924 | 0.991 / 3.703 | +0.228 / +2.778 |
| Search p95 latency | 0.81 ms | 1.25 ms | +0.44 ms |

Paired cluster bootstrap over identities (`2,000` samples) gave `ΔRank-1 = +0.382 [+0.265, +0.500]` and `ΔmAP = +0.353 [+0.254, +0.447]` (`W/T/L = 27/18/3`).

## 5. Stratified Generalization, Uncertainty, and Failure Breakdown (`expansion_8cam`)

| Pool | Queries (PIDs) | Frozen R1 / mAP | Epoch 5 R1 / mAP | ΔR1 [95% CI] | W/T/L |
|---|---:|---:|---:|---:|---:|
| All labeled | 596 (81) | 48.66% / 22.17% | 83.56% / 73.67% | +0.349 [+0.296, +0.404] | 63 / 18 / 0 |
| Validation split | 265 (39) | 51.70% / 26.60% | 85.66% / 73.94% | +0.341 [+0.264, +0.426] | 31 / 8 / 0 |
| Unseen non-split | 331 (42) | 53.47% / 25.25% | 83.69% / 77.62% | +0.303 [+0.249, +0.362] | 32 / 10 / 0 |
| Sensitivity (excl. 2 flagged PIDs) | 587 (80) | 48.55% / 22.08% | 83.48% / 73.39% | +0.349 [+0.294, +0.406] | 62 / 18 / 0 |

- **Rank-1 transitions (all labeled):** `217` misses fixed, `9` hits regressed (`24:1` ratio), `89` missed by both.
- **Per-camera Rank-1:** every camera (0–7) improved by `+26.3 pp` (`cam_4`: `52.6% → 78.9%`) to `+46.5 pp` (`cam_5`: `32.1% → 78.6%`). Peak camera: `cam_6` (`60.9% → 95.7%`).
- **Difficult cases (`expansion_8cam`):**
  - `small_crop` (`n=247`): R1 `28.7% → 72.5%`, mAP `12.3% → 63.8%`.
  - `low_confidence` (`n=59`): R1 `8.5% → 50.8%`, mAP `4.1% → 46.1%`.
  - `occluded_or_crowded` (`n=517`): R1 `46.2% → 82.6%`, mAP `20.3% → 72.4%`.
  - `extreme_lighting` (`n=87`): R1 `46.0% → 78.2%`, mAP `22.5% → 71.8%`.
- **Cross-camera association (`expansion_8cam`, `2,444` GT pairs):**

| Variant | Frozen F1 (P / R / FP / wrong tr.) | Epoch 5 F1 (P / R / FP / wrong tr.) |
|---|---|---|
| Appearance | 0.1519 (0.935 / 0.083 / 14 / 7) | 0.4722 (0.928 / 0.317 / 60 / 14) |
| Generic window | 0.1078 (0.915 / 0.057 / 13 / 6) | 0.2898 (0.948 / 0.171 / 23 / 9) |
| Adjacency | 0.1034 (0.912 / 0.055 / 13 / 6) | 0.3038 (0.939 / 0.181 / 29 / 11) |
| Timing | 0.1343 (0.860 / 0.073 / 29 / 21) | 0.3523 (0.938 / 0.217 / 35 / 18) |
| Combined topology | 0.0744 (0.856 / 0.039 / 16 / 16) | 0.2342 (0.959 / 0.133 / 14 / 10) |

Note: On `expansion_8cam`, Epoch 5 **combined topology** both increased recall (`0.039 → 0.133`) and improved precision (`0.856 → 0.959`) while lowering false merges (`16 → 14`) and wrong camera transitions (`16 → 10`).

## 6. Embedding Separation and Threshold Calibration (Phase 4F)

Across `161,514` cross-camera impostor pairs and `2,444` genuine pairs (`expansion_8cam`):
- **Frozen:** genuine `0.8341 ± 0.0748`, impostor `0.7952 ± 0.0678`, gap `0.0389`, Cohen's d `0.545`, ROC-AUC `0.673`, PR-AUC `0.081`.
- **Epoch 5:** genuine `0.9059 ± 0.0598`, impostor `0.7321 ± 0.0612`, gap `0.1737` (`4.5×` wider), Cohen's d `2.871` (`5.3×` stronger), ROC-AUC `0.967`, PR-AUC `0.723` (`8.9×` higher).
- **Hardest impostor pair:** Frozen `cos=0.9554`, Epoch 5 `cos=0.9624` (consecutive PIDs in Sequence 1; warrants manual review in Phase 5).

Thresholds were calibrated ONLY on the `40` validation-split PIDs and evaluated out-of-sample on the `57` unseen non-split PIDs (`1,395` genuine, `50,825` impostor pairs). **Production defaults were not modified.**

| Operating point | Frozen (unseen non-split) | Epoch 5 (unseen non-split) |
|---|---|---|
| Existing prod default (`cos=0.70`, `score=0.85`) | P=2.8%, R=93.4%, F1=0.054, FAR=89.1% | P=3.9%, R=99.5%, F1=0.075, FAR=67.7% |
| Validation-cal FAR ≤ 1% (`cos=0.915` / `0.890`) | P=36.7%, R=10.2%, F1=0.159, FAR=0.48% | P=77.8%, R=71.5%, F1=0.745, FAR=0.56% |
| Validation-cal max F1 (`cos=0.905` / `0.895`) | P=26.7%, R=15.1%, F1=0.192, FAR=1.14% | P=81.9%, R=69.5%, F1=0.752, FAR=0.42% |

**Proposed (not applied) operating range for Phase 5 review:** cosine `0.890–0.895` (`score=0.9450–0.9475`) for Epoch 5 automatic links, keeping weaker candidates review-only.

## 7. Application Validation and Fixes (Phase 4E)

Code audit uncovered and fixed two propagation gaps:
1. `app/association/archive.py` previously hardcoded `encoder="clip-reid-frozen-cls-proj-v1"` inside `associate_results()`. Added an optional `encoder` argument (passed by `app/api/archive_search.py` as `f"{model_id}:{preprocessing}"`), included `encoder` in the returned summary, and rejected mixed `appearance_encoder` values.
2. `scripts/evaluation/archive_association.py` previously queried only the frozen model and `resolve_reid()`. Updated it to resolve the plan's pinned `scope.features.appearance` via `archive_identity()` and pass the real encoder string to `associate_results()`.

New automated test suite `tests/integration/test_phase4_encoder_isolation.py` (6 tests) verifies encoder propagation, mixed-encoder rejection, cross-model `1280`-d `AppearanceIndex` rejection, invalid/non-normalized `checked_vector` rejection, fail-closed missing/corrupted encoder resolution (no fallback to `base`), pinned `stage2:` resolution in `archive_association.py`, and unchanged text-only / combined RRF fusion.

**Unavailable / deferred checks (explicitly documented):**
- Live PostgreSQL + pgvector container indexing, restart persistence, archive transfer, and UI review/undo flows (Docker daemon stopped; `FreeRamGB=2.37`).
- Single-camera IDF1 / IDSW deltas (detection and tracking held identical by design).
- GPU utilization / VRAM (CPU-only host).
- End-to-end text-only and combined RRF human-labeled retrieval accuracy (semantic 512-d path unchanged; verified via unit/integration tests).

## 8. Answers to Evaluation Questions

1. **Which model performs better and under what conditions?** Epoch 5 decisively outperforms Frozen across all 8 cameras, all 4 evaluation pools, all 5 association variants, and every difficult-case stratum (`small_crop`, `low_confidence`, `occluded_or_crowded`, `extreme_lighting`).
2. **Is the improvement statistically and practically meaningful?** Yes: paired identity-cluster bootstrap 95% CIs exclude zero by a wide margin (`+0.349 [+0.296, +0.404]` R1, `+0.515 [+0.477, +0.553]` mAP; `63` wins, `18` ties, `0` losses).
3. **Does the candidate introduce additional false matches?** Yes under uncalibrated raw thresholds (`cos=0.70` default): absent-person FAR moved from `1/17` to `2/17`, wrong-accept rate on queries from `1.01%` to `2.18%`, and appearance-only false merges from `14` to `60`. However, combined topology lowered false merges (`16 → 14`) and wrong transitions (`16 → 10`), and calibrated `cos=0.895` kept unseen impostor FAR at `0.42%` with `4×` higher F1.
4. **Is the candidate overfitting to the SCOUT dataset?** Within Sequence 1, there is minimal validation-vs-unseen gap (`85.66%` vs `83.69%` R1; `73.94%` vs `77.62%` mAP; `32/10/0` W/T/L on unseen PIDs). However, cross-sequence and cross-site generalization remain untested until Sequence 2 and the sealed 48 held-out / 10 faculty evaluations (Phase 6 / M17b).
5. **Are threshold adjustments necessary?** Yes. Both models suffer high raw-pair FAR at `cos=0.70`; Epoch 5 should be paired with model-specific thresholds (`cos ≈ 0.890–0.895` for review-free links) calibrated and locked in Phase 5.
6. **Additional computational requirements?** Effectively neutral: identical `1280`-d storage (`5,128` raw bytes/track), steady RAM (`730` vs `735` MiB), cold load faster or equal (`3.16s` vs `4.98s`), uncontended inference `+34 ms/crop` (`1.21×`), search p95 `< 2 ms`.
7. **Integration or compatibility problems?** Two encoder-propagation gaps were found and fixed (`app/association/archive.py`, `scripts/evaluation/archive_association.py`). Live Postgres/worker restart testing awaits Docker startup.
8. **Ready for the next integration phase?** **CONDITIONAL GO** — ready to enter Phase 5 (threshold calibration, rollback rehearsal, and live disposable-DB checks). Do NOT promote to default until Phase 5 and Phase 6/M17b held-out evaluations pass.

## 9. Reproducible Commands

```powershell
# 1. Check isolated Docker environment (does not touch dev services)
powershell -ExecutionPolicy Bypass -File scripts/evaluation/epoch5_env.ps1 -Action check

# 2. Build frozen fixtures (read-only over verified tracking/crops & MOT GT)
.venv-worker\Scripts\python.exe -m scripts.evaluation.prepare_epoch5_pilot --scopes pilot_2cam expansion_8cam

# 3. Encode two-camera pilot (resumable per camera)
.venv-worker\Scripts\python.exe -m scripts.evaluation.run_epoch5_comparison --scope pilot_2cam --models control candidate

# 4. Expand candidate to eight cameras reusing pilot_2cam embeddings
.venv-worker\Scripts\python.exe -m scripts.evaluation.run_epoch5_comparison --scope expansion_8cam --models candidate --reuse-scope pilot_2cam

# 5. Evaluate metrics and threshold calibration plots
.venv-worker\Scripts\python.exe -m scripts.evaluation.evaluate_epoch5_comparison --scope pilot_2cam
.venv-worker\Scripts\python.exe -m scripts.evaluation.evaluate_epoch5_comparison --scope expansion_8cam
.venv-worker\Scripts\python.exe -m scripts.evaluation.analyze_epoch5_thresholds --scope pilot_2cam
.venv-worker\Scripts\python.exe -m scripts.evaluation.analyze_epoch5_thresholds --scope expansion_8cam
```
