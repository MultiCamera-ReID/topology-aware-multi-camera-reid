# CLIP-ReID Epoch 5 — Phase 5A Threshold Calibration Report

**Recommendation:** **`CONDITIONAL GO TO PHASE 5B`**
Keep `ARCHIVE_REID_MODEL=base` as the production default and keep Epoch 5 **experimental / review-only** (`auto_link_enabled: false`) until Phase 5B rollback/live-DB rehearsal and M17b held-out evaluations complete.

## 1. Existing Threshold Inventory

Verified across the repository on `integration/clipreid-epoch5` (base commit `50dadb9`):

| File / symbol | Current value | Score space & math | Applies to | Configurable? | Effect |
|---|---|---|---|---|---|
| `app/association/resolve.py` (`MIN_SCORE`) | `0.85` | `base = (cos + 1)/2` → **`cos = 0.70`** | Cross-camera clustering (`resolve`) | Now accepts opt-in `min_score` / `policy` | Automatic linking / clustering |
| `app/association/resolve.py` (`MARGIN`) | `0.01` | `base` diff → **`Δcos = 0.02`** | Ambiguity runner-up gap | Now accepts opt-in `margin` / `policy` | Automatic linking / ambiguity |
| `app/association/spatial.py` (`apply_ground`) | uses `floor` (`0.85`) | `(cos + 1)/2 < floor` | Spatial-bridged links | Via caller `floor` | Acceptance |
| `app/topology/evidence.py` (`RULES["cosine"]`, `RULES["margin"]`) | `0.90`, `0.035` | Raw cosine `[-1, 1]` | Map edge estimation & suggestions | Hardcoded dict | Suggestion acceptance |
| `app/reid/search.py` (`AppearanceIndex.search`) | `threshold=None`, `margin=0` | Raw cosine `[-1, 1]` | Direct appearance search | Function args | Ranking / acceptance |
| `app/reid/semantic.py` (`rank_candidates`) | `text=0.27` (+scale), `image=0.80` | Raw cosine | Legacy semantic rerank | Hardcoded | Combined acceptance |
| `app/search/archive_ranking.py` (`DEPTH`, `RRF_K`) | `768`, `60` | Equal-weight RRF | Archive combined search | Constants | Ranking only |
| `app/api/archive_search.py` (`_near_best`, chrono floor) | `best - 0.05` / `best * 0.8` | Similarity | Chronological shortlist | Hardcoded | Shortlist filtering |
| `app/api/archive_journey.py` (`SHORTLIST`, `RESULT_LIMIT`) | `120`, `30` | Soft topology score | Journey candidates | Constants | Ranking only |

**Critical distinction:** `app/association/resolve.py` operates in **unit-interval score space** `(cos + 1)/2`, NOT raw cosine. `MIN_SCORE=0.85` corresponds to `cos=0.70`, and `MARGIN=0.01` corresponds to `Δcos=0.02`.

## 2. Calibration Protocol and Disclosure

- **Artifacts reused read-only:** `artifacts/epoch5_phase4/embeddings/expansion_8cam/{control,candidate}.npz` and `fixtures/expansion_8cam.json` (`1,308` tracks, `596` cross-camera queries across `81` PIDs, `17` absent single-camera tracks, `2,444` GT cross-camera pairs, `161,514` impostor pairs). Zero embeddings were regenerated; no Docker/GPU/training/tracking ran.
- **Sealed partitions preserved:** `48` held-out test PIDs, `10` faculty PIDs, and Sequence 2 were **not accessed**.
- **Prior exploratory exposure disclosure:** All `81` cross-camera PIDs and `17` absent tracks were previously reported in Phase 4 (`expansion_8cam`). Therefore Phase 5A uses **5-fold identity-disjoint grouped cross-validation** (all tracks of a PID stay in one fold) and still requires fresh confirmation on M17b held-out data.
- **Absent-sample caveat:** Only **`17`** absent-person tracks exist (`1/17 = 5.88%` step granularity). Low absent-FAR claims cannot be asserted statistically from `n=17`.
- **Distinct metrics:** Pairwise FAR (`161,514` pairs), query wrong-accept (`596` queries), absent-person FAR (`17` tracks), transitive association false merges (`resolve()`), and journey continuation wrong-accepts are all reported separately.
- **Selection rule:** Prioritize reducing false merges and wrong automatic accepts to `<=` the frozen baseline while maximizing `F0.5` (precision-weighted) and preserving useful recall/coverage.

## 3. Main Comparison Table (`expansion_8cam`)

- **Frozen default:** `frozen-default-v1` (`e9a5adfe...`), `score=0.850` (`cos=0.700`), `margin=0.010` (`Δcos=0.020`).
- **Epoch 5 calibrated:** `epoch5-conservative-v1` (`7408dd34...`), `score=0.970` (`cos=0.940`), `margin=0.010` (`Δcos=0.020`), `review_min_score=0.880` (`cos=0.760`), **`auto_link_enabled: false`**.

| Metric | Frozen | Epoch 5 current (`cos=0.70`) | Epoch 5 calibrated (`cos=0.94`) |
|---|---:|---:|---:|
| Rank-1 (ranking unchanged) | 48.66% | 83.56% | **83.56%** |
| mAP (ranking unchanged) | 22.17% | 73.67% | **73.67%** |
| Precision (query acceptance) | 90.41% | 88.10% | **94.23%** |
| Recall (query acceptance) | 11.19% | 19.04% | **16.58%** |
| F1 (query acceptance) | 0.199 | 0.313 | **0.282** |
| F0.5 (query acceptance) | 0.374 | 0.511 | **0.487** |
| Wrong acceptance rate (`n=596`) | 1.01% (6/596) | 2.18% (13/596) | **0.84% (5/596)** |
| Absent false acceptance (`n=17`) | 5.88% (1/17) | 11.76% (2/17) | **5.88% (1/17)** |
| False rejection rate (`n=596`) | 87.92% | 79.19% | **82.72%** |
| Automatic coverage (`n=613`) | 11.91% | 20.55% | **16.97%** |
| Appearance false merges (`resolve`) | 14 | 60 | **7** (-88% vs prod, -50% vs frozen) |
| Topology false merges (`resolve`) | 16 | 14 | **1** (-94% vs frozen) |
| Topology association F1 (P / R) | 0.074 (85.6% / 3.9%) | 0.234 (95.9% / 13.3%) | **0.127 (99.4% / 6.8%)** |
| Search latency (median / p95, matrix) | 0.065 / 0.082 ms | — | **0.066 / 0.084 ms** |

*Note:* Appearance association F1 / F0.5 at `cos=0.94`: Frozen `0.152 / 0.305` (P `93.5%`, wrong tr. `7`) → Epoch 5 current `0.472 / 0.670` (P `92.8%`, wrong tr. `14`) → **Epoch 5 calibrated `0.408 / 0.630` (P `98.9%`, wrong tr. `2`)**. Combined topology wrong transitions dropped `16 → 10 → 1`.

## 4. Key Findings

1. **Why Phase 4's `cos=0.890–0.895` hypothesis was insufficient for `resolve()`:** At `cos=0.890`, independent pair-level F1 peaked, **but** query wrong-accept stayed at `13/596` (`2.18%`), absent FAR stayed at `2/17` (`11.76%`), and transitive appearance-only false merges stayed at `57` because one high-similarity bridge pair merges two entire clusters. Moving to `cos=0.940` (`score=0.970`) broke that bridge merge (`50 → 7` appearance FP, `2 → 1` topology FP) while keeping `2×` Frozen's F0.5.
2. **5-fold identity-grouped CV agreement:** Under the `≤ 1%` wrong-accept cap, CV independently selected **`median cos = 0.940, Δcos = 0.020`** (`mean val P = 93.9%, R = 17.0%, F0.5 = 0.480, WA = 1.16%`) vs Frozen (`med cos = 0.870, Δcos = 0.030, val P = 92.5%, R = 9.1%, F0.5 = 0.310`).
3. **Equivalent coverage comparison:** At Frozen's automatic coverage (`11.91%`), Epoch 5 (`cos=0.960`) achieved `P = 95.45%`, `WA = 0.34% (2/596)` (`3×` fewer wrong accepts than Frozen!).
4. **Margin & ambiguity root cause:** Identity-aware margin diagnostics showed that skipping same-PID track competitors raised Epoch 5 query recall from **`18.7% → 74.0%`** at `cos=0.89, Δcos=0.02` (`P = 93.8%`). Most rejected genuine matches are **not** low similarity—they are **fragmented tracklets of the same person competing against each other** under the runner-up gap!
5. **Combined topology synergy:** At `cos=0.880` with `s_mar=0.020 (Δcos=0.040)`, combined topology achieved **`P = 100.0%, FP = 0, R = 9.5%, F0.5 = 0.343`**, showing margin tightening plus topology constraints can recover extra recall safely once validated on held-out data.
6. **Journey continuation (separate operation):** At `cos=0.900` (`score=0.950`), Epoch 5 achieved `P = 86.4%`, `Cov = 39.6%`, `WA = 5.37%` (vs Frozen `cos=0.700`: `P = 55.6%`, `Cov = 30.2%`, `WA = 13.42%`). Keep journey continuation review-only.
7. **Three-level confidence policy (HIGH / MEDIUM / LOW):** With `HIGH: cos >= 0.940, Δcos >= 0.020` and `MEDIUM (review-only): cos >= 0.760`, Epoch 5 retains **`83.6%` Rank-1 recall** across `HIGH + MEDIUM` while isolating uncertain candidates for operator review. Retrieval ranking is completely unaffected.

## 5. Model-Specific Opt-In Implementation

- Added [app/association/policy.py](../../app/association/policy.py): `ThresholdPolicy`, `frozen_default_policy`, `load_policy`, `classify_confidence`, `check_cached_policy`, `score_from_cosine`. Validated ranges, full 64-hex model fingerprint binding, SHA-256 policy identity, fail-closed missing/mismatched rejection, and stale-cache rejection.
- Added optional `min_score` / `margin` kwargs to `resolve()` in [app/association/resolve.py](../../app/association/resolve.py) and optional `policy` kwarg to `associate_results()` in [app/association/archive.py](../../app/association/archive.py) (enforcing `policy.check_model(...)` and recording `policy_identity`). All existing constants and callers remain unchanged.
- Added [configs/experiments/clipreid_epoch5_thresholds.yaml](../../configs/experiments/clipreid_epoch5_thresholds.yaml) with `frozen-default-v1` and `epoch5-conservative-v1` (`auto_link_enabled: false`, `status: experimental`).
- No database schema changes were required.

## 6. Known Limitations

- Single-sequence (`Sequence 1`) exploratory calibration; cross-sequence/site generalization remains untested until Sequence 2 and sealed M17b (`48` held-out + `10` faculty IDs).
- Absent-person sample size is small (`n=17`), limiting statistical confidence in open-set FAR.
- Transitive false merges in `resolve()` remain sensitive to single high-similarity bridge pairs (especially consecutive similar-clothing companions).
- Fragmented ByteTrack tracklets penalize the standard runner-up margin (`19%` vs `74%` identity-aware recall).
- Live PostgreSQL container replay and operator review UI verification remain deferred (Phase 5B).

## 7. Reproduction

```powershell
# Re-run Phase 5A calibration sweeps, 5-fold grouped CV, and plots
.venv-worker\Scripts\python.exe -m scripts.evaluation.calibrate_epoch5_policy --scope expansion_8cam

# Validate YAML policy loading & fingerprints
.venv-main\Scripts\python.exe -c "from pathlib import Path; from app.association.policy import load_policy; print(load_policy(Path('configs/experiments/clipreid_epoch5_thresholds.yaml'), '0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e').identity)"
```

Private generated outputs under `artifacts/epoch5_phase5a/`: `calibration.json`, `sweep.csv`, and plots (`coverage_vs_precision.png`, `false_acceptance_vs_threshold.png`, `association_false_merges_f05.png`, `roc_pr_curves.png`).
