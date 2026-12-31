# CLIP-ReID Epoch 5 — Phase 6A Held-Out Evaluation Report (M17b)

**Recommendation:** **`GO TO PHASE 6B`**

On the locked M17b held-out labelled crop test (`232` queries, `464` gallery crops, `48` reserved identities, SCOUT Sequence 1 cameras `0–7`, frames `9650–11310`), the fine-tuned Epoch 5 encoder outperformed the Frozen baseline by **`+58.62 pp` Rank-1** (95% identity-grouped bootstrap CI **`[+49.58, +67.69] pp`**) and **`+68.89 pp` mAP** (95% CI **`[+64.12, +73.43] pp`**), winning **`47/48`** identities on mAP (`47` wins, `0` ties, `1` loss) with zero integrity or leakage failures. The pre-frozen `epoch5-conservative-v1` threshold policy generalized with **zero recalibration**, producing **`0/232 (0.00%)`** simulated wrong high-confidence accepts (versus `24/232 (10.34%)` for Frozen's default policy) while keeping operational `auto_link_enabled=false`.

- **Pre-evaluation protocol lock commit:** `096f17e` on `integration/clipreid-epoch5` ([CLIPREID_EPOCH5_PHASE6A_PROTOCOL.md](CLIPREID_EPOCH5_PHASE6A_PROTOCOL.md))
- **Evaluation tooling:** [evaluate_epoch5_heldout.py](../../scripts/evaluation/evaluate_epoch5_heldout.py)
- **Private outputs (gitignored):** `artifacts/epoch5_phase6a/` (`protocol_lock.json`, `leakage_audit.json`, `query_gallery_manifest.json`, `embeddings_frozen.npy`, `embeddings_epoch5.npy`, `rankings_*.json`, `metrics.json`, `failure_cases.json`, `crops/`)
- **Strictly sealed & untouched:** 10 reserved faculty demonstration identities (PIDs checked for disjointness only; zero faculty images opened), all SCOUT Sequence 2 data, model weights, original dataset files, and `ARCHIVE_REID_MODEL=base` default.

## 1. Dataset Integrity & Leakage Audit

All locked input SHA-256 checksums matched byte for byte prior to extraction and scoring:
- `sequence_1_heldout.csv`: `7f18c5e12608e92814f30caac6db5e7c8dd2917ea8209b6f685679e0454bf351`
- `models/ViT-B-16.pt`: `5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f`
- `artifacts/replay05/registry/0e3ab08e.../visual.npz`: `9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb`
- `artifacts/replay05/registry/0e3ab08e.../model.json`: `f07c23eccc292842228a52cc0e6b636c4b2c70c8499a9a0e37616a519dfed853`
- `configs/experiments/clipreid_epoch5_thresholds.yaml`: `c7161f37f8639d0cef9ef48c0d3fdd162a41ee5ab5a6ea943532ef1afbf3754a`

| Audit Check | Observed | Status |
|---|---:|---|
| Manifest / extracted rows | `696` / `696` (`232` query, `464` gallery) | PASS |
| Unique source JPEGs / missing / invalid boxes | `538` / `0` / `0` | PASS |
| Duplicate manifest rows | `0` | PASS |
| Unique identities / cameras / frame range | `48` / `0–7` / `9650–11310` | PASS |
| Single-camera PIDs / queries lacking cross-cam positive | `0` / `0` | PASS |
| PID overlap: `train` (301) / `val` (42) / `expanded` (1,127) / `faculty` (10) | `0` / `0` / `0` / `0` | PASS |
| Frame overlap with Phase 4 fixtures | `0` | PASS |
| Crop-hash overlap: Q-vs-G / dev / expanded / internal dup groups | `0` / `0` / `0` / `0` | PASS |
| Shared `(camera, frame)` across different people in Q & G | `37` (same-cam excluded at scoring) | INFO |

**Scope caveat:** Because whole-camera Sequence 1 MP4s were previously used during application development, this is a **held-out labelled crop test within the same site**, not an independent cross-site or Sequence 2 evaluation.

## 2. Held-Out Comparison Table

All retrieval metrics exclude same-camera gallery candidates (`app.reid.metrics.retrieval()`). Threshold metrics use the **frozen** policies with zero recalibration (Epoch 5 `epoch5-conservative-v1:7408dd34...` vs Frozen `frozen-default-v1:571a6572...`). Acceptance columns reflect **identity-aware runner-up margin** and **simulated eligibility** (`auto_link_enabled=false` remains enforced in Epoch 5).

| Metric | Frozen (`base`) | Epoch 5 (`0e3ab08e...`) | Difference |
|---|---:|---:|---:|
| **Rank-1** | `37.07%` | **`95.69%`** | **`+58.62 pp`** |
| **Rank-5** | `68.53%` | **`98.71%`** | **`+30.17 pp`** |
| **Rank-10** | `78.88%` | **`98.71%`** | **`+19.83 pp`** |
| **mAP** | `21.70%` | **`90.59%`** | **`+68.89 pp`** |
| **MRR** | `50.97%` | **`97.03%`** | **`+46.07 pp`** |
| **Precision** (simulated high-conf) | `68.83%` | **`100.00%`** | **`+31.17 pp`** |
| **Recall** (simulated high-conf) | `22.84%` | **`48.71%`** | **`+25.86 pp`** |
| **Wrong acceptance** (query-level) | `24/232 (10.34%)` | **`0/232 (0.00%)`** | **`-10.34 pp`** |
| **Review coverage** (`medium`) | `155/232 (66.81%)` | **`119/232 (51.29%)`** | `-15.52 pp` |
| **High-confidence coverage** | `77/232 (33.19%)` | **`113/232 (48.71%)`** | `+15.52 pp` |
| **Inference latency** (CPU batch 16) | `116.55 ms/crop` (`8.58/s`) | `268.19 ms/crop` (`3.73/s`) | `+151.64 ms/crop` |
| **Peak RSS** (`rss_after_load` / post-encode) | `1,150.6` / `1,028.6 MiB` | `1,151.4` / `534.7 MiB` | `+0.8 MiB` load |

*Notes:*
- **Naive raw rank-2 margin (transparency):** Frozen `TP=35, FP=21 (9.05%), Prec=62.50%, Rec=15.09%`; Epoch 5 `TP=15, FP=0 (0.00%), Prec=100.00%, Rec=6.47%` (low recall because duplicate-identity crops crowd rank 2).
- **Absent-person rejection:** `NOT AVAILABLE` on the closed-set M17b manifest (every query has at least one cross-camera positive).
- **Latency note:** Inference timings were measured sequentially on CPU under tight host RAM (`1.95 GiB` free); controlled uncontended Phase 4 micro-benchmark (`161.60` vs `195.82 ms/crop`) and Phase 5C warm end-to-end medians (`582.41` vs `611.27 ms`) show smaller overhead under balanced load.
- **Model load time:** Frozen `34.67 s`, Epoch 5 `27.14 s` (cold CPU disk read). Embedding norms: `[1.000000, 1.000000]` for both models (`696 × 1280` `float32`).

## 3. Statistical Uncertainty & Paired Comparisons

Identity-grouped nonparametric bootstrap (`10,000` resamples, RNG seed `42`, resampling `48` whole identities):

| Metric | Frozen 95% CI | Epoch 5 95% CI | Paired Diff (`Epoch 5 − Frozen`) 95% CI |
|---|---|---|---|
| **Rank-1** | `[28.44%, 45.49%]` | **`[92.66%, 98.12%]`** | **`[+49.58, +67.69] pp`** |
| **Rank-5** | `[61.09%, 75.39%]` | **`[97.11%, 100.00%]`** | **`[+23.28, +37.56] pp`** |
| **Rank-10** | `[72.33%, 84.52%]` | **`[97.11%, 100.00%]`** | **`[+14.12, +26.42] pp`** |
| **mAP** | `[17.59%, 26.26%]` | **`[86.86%, 93.85%]`** | **`[+64.12, +73.43] pp`** |
| **MRR** | `[43.88%, 57.68%]` | **`[94.86%, 98.74%]`** | **`[+38.96, +53.32] pp`** |

- **Paired query outcomes (`n=232`):** **`139` corrected by Epoch 5**, **`3` regressed**, `83` correct under both, `7` incorrect under both.
- **Per-identity wins / ties / losses (`n=48`):** Rank-1 **`43 / 4 / 1`**, mAP **`47 / 0 / 1`**.

## 4. Per-Camera & Camera-Pair Breakdown

| Query Camera | Queries | Frozen Rank-1 / mAP | Epoch 5 Rank-1 / mAP |
|---|---:|---:|---:|
| `0` | `31` | `32.26%` / `19.60%` | **`93.55%`** / `92.07%` |
| `1` | `31` | `22.58%` / `17.62%` | **`100.00%`** / `90.56%` |
| `2` | `31` | `38.71%` / `20.00%` | **`100.00%`** / `92.18%` |
| `3` | `24` | `45.83%` / `24.67%` | **`95.83%`** / `92.14%` |
| `4` | `24` | `50.00%` / `27.76%` | **`100.00%`** / `92.79%` |
| `5` | `25` | `32.00%` / `24.23%` | **`100.00%`** / `92.89%` |
| `6` | `33` | `45.45%` / `22.67%` | **`87.88%`** / `85.30%` |
| `7` | `33` | `33.33%` / `19.64%` | **`90.91%`** / `88.55%` |

- **Most difficult Epoch 5 camera pairs (all still far above Frozen):** `0→6` & `0→7` (`q=16`, `87.50%` R1 / `90.40%` mAP vs Frozen `50.00%` / `28.60%`), `6→7` (`q=33`, `87.88%` R1 / `85.30%` mAP vs Frozen `45.45%` / `22.67%`), `0→5` (`q=20`, `90.00%` R1 / `88.85%` mAP vs Frozen `40.00%` / `24.84%`), and `7→6` (`q=33`, `90.91%` R1 / `88.55%` mAP vs Frozen `33.33%` / `19.64%`). Cameras `6` and `7` remain slightly harder than `1/2/4/5`. *(Note: `(query_cam → positive_cam)` shares queries across positive cameras for multi-camera PIDs against the full cross-camera gallery.)*

## 5. Failure Cases & Generalization Analysis

- **All `3` Epoch 5 regressions** placed the true identity at Rank `2` or `3` (all Rank-5 hits), and **all `3` were safely routed to `medium` (review-only)**: two fell below `min_score=0.970` (`0.9503`, `0.9590`), and one fell under `ambiguous_runner_up` (`top1=0.9780`, `runner_up=0.9702`, gap `0.0078 < 0.010`). Exact query details remain private in `artifacts/epoch5_phase6a/failure_cases.json`.
- **Zero wrong high-confidence accepts** for Epoch 5 (`0/113` simulated high-confidence matches wrong), versus `24/77` (`31.2%` error rate among high-confidence accepts) for Frozen.

| Benchmark (Protocol) | Queries / IDs | Frozen R1 / mAP | Epoch 5 R1 / mAP |
|---|---:|---:|---:|
| M17a Validation (labelled crops, frames `7800–9599`) | `187` / `42` | `40.64%` / `25.02%` | `97.33%` / `90.26%` |
| **M17b Held-Out (labelled crops, frames `9650–11310`)** | **`232` / `48`** | **`37.07%` / `21.70%`** | **`95.69%` / `90.59%`** |
| Phase 4 8-cam Application (auto-tracked tracks) | `596` / `81` | `48.66%` / `22.17%` | `83.56%` / `73.67%` |
| Phase 4 Unseen Non-Split (auto-tracked tracks) | `331` / `42` | `53.47%` / — | `83.69%` / `77.62%` |

- **Validation-to-test gap (comparable labelled-crop protocol):** Epoch 5 shifted only **`-1.64 pp` on Rank-1** (`97.33% → 95.69%`) and **`+0.33 pp` on mAP** (`90.26% → 90.59%`). There is **no evidence of overfitting** to the validation identities.
- The gap between M17b labelled crops (`95.69%` / `90.59%`) and Phase 4 auto-tracked tracks (`83.56%` / `73.67%`) reflects **protocol differences** (manual clean crops + `464`-crop gallery vs noisy detector/tracker crops + `1,308`-track gallery + absent persons), not overfitting.

## 6. Answers to Required Questions

1. **Does Epoch 5 outperform Frozen on held-out identities?** Yes, decisively on every metric and all 8 cameras.
2. **How large is the improvement?** `+58.62 pp` Rank-1, `+30.17 pp` Rank-5, `+68.89 pp` mAP, `+46.07 pp` MRR.
3. **Are differences statistically meaningful?** Yes; every paired 95% identity-bootstrap CI excludes zero by a wide margin (`Rank-1 [+49.58, +67.69] pp`, `mAP [+64.12, +73.43] pp`).
4. **Evidence of overfitting?** No within-site overfitting: Epoch 5 held-out mAP (`90.59%`) slightly exceeded validation mAP (`90.26%`), and Rank-1 dropped only `1.64 pp`.
5. **Difficult camera pairs?** Cameras `6` and `7` (pairs `0→6`, `0→7`, `6→7`, `7→6`) had the lowest Rank-1 (`87.50%–90.91%`), still well above Frozen (`33.33%–50.00%`).
6. **Did the fixed calibration policy generalize?** Yes: `epoch5-conservative-v1` achieved `100.00%` simulated precision (`0/232` wrong accepts) and `48.71%` high-confidence coverage with zero recalibration.
7. **Serious false-match regressions?** None; all 3 Epoch 5 regressions were Rank-2/3 misses safely placed in `medium` review-only.
8. **Suitable for continued integration?** Yes — keep `base` default and `auto_link_enabled=false` during rollout while proceeding to Phase 6B.
9. **What remains unverified before release?** Cross-site / Sequence 2 evaluation, open-set absent-person FAR at scale (closed-set M17b cannot measure it), browser UI review/undo walkthrough with built `web/dist`, and combined-branch regression with `projectV3`.

## 7. Reproduction Commands

```powershell
# Verify integrity & extract lossless crops (already locked at 096f17e)
.venv-worker\Scripts\python.exe scripts/evaluation/evaluate_epoch5_heldout.py --mode audit

# Sequential CPU inference + analysis (reuses cached crops/embeddings)
.venv-worker\Scripts\python.exe scripts/evaluation/evaluate_epoch5_heldout.py --mode encode --model frozen --batch-size 16
.venv-worker\Scripts\python.exe scripts/evaluation/evaluate_epoch5_heldout.py --mode encode --model epoch5 --batch-size 16
.venv-worker\Scripts\python.exe scripts/evaluation/evaluate_epoch5_heldout.py --mode analyze
```

**Cleanup & Integrity Verified:** Temporary `artifacts/encoders` junction removed (`False`); `artifacts/replay05/registry/` intact (`model.json` 864 B, `visual.npz` 344,608,288 B).
