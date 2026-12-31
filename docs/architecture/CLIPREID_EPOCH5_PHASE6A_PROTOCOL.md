# CLIP-ReID Epoch 5 — Phase 6A Locked Evaluation Protocol (M17b)

**Status:** **LOCKED PRE-EVALUATION** (committed locally on `integration/clipreid-epoch5` **before** opening held-out crop pixels, extracting crops, or running inference).

No model weights, preprocessing transforms, threshold policies, query/gallery definitions, exclusion rules, or metrics may be altered after inspecting held-out results.

## 1. Scope and Boundaries

- **Evaluation type:** **Held-out labelled crop test within the same site (SCOUT Sequence 1, cameras 0–7).**
- **Prior footage exposure disclosure:** Whole-camera Sequence 1 MP4s (including later frame intervals) have previously been used for application development and offline Phase 4/5 verification. Therefore, this test evaluates **generalization to reserved Sequence 1 identities and frames** — it does **not** establish independent cross-site generalization or Sequence 2 end-to-end performance.
- **Strictly excluded / sealed:**
  - The **10 reserved faculty demonstration identities** (`sequence_1_faculty.csv`, frames `11400–11959`): PIDs are read **only** for identity-disjointness checking; **zero** faculty images or crops are opened, extracted, or scored.
  - **SCOUT Sequence 2** (all frames and cameras): **not** accessed or evaluated in Phase 6A.
- **No retraining, tuning, or default changes:**
  - `ARCHIVE_REID_MODEL=base` remains the global default.
  - `epoch5-conservative-v1` remains `auto_link_enabled=false` (`status=experimental`).

## 2. Locked Inputs and Checksums

| Asset | Expected Identity / SHA-256 |
|---|---|
| Base Git commit | `aa66532` on `integration/clipreid-epoch5` (this protocol commit is immediately after) |
| Control model (`base` / Frozen) | `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` |
| Control preprocessing | `clip-reid-frozen-cls-proj-v1` (256×128 RGB, mean=0.5, std=0.5, L2-norm concat CLS+proj = 1280-d) |
| Base weights (`models/ViT-B-16.pt`) | `5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f` |
| Candidate model (Epoch 5) | `0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e` |
| Candidate checkpoint SHA-256 | `b6543c4470f29576ad472afe5a2f74085409ea37e2a1d586e143b36417ada0de` |
| Candidate registry `visual.npz` SHA-256 | `9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb` |
| Candidate registry `model.json` SHA-256 | `f07c23eccc292842228a52cc0e6b636c4b2c70c8499a9a0e37616a519dfed853` |
| Candidate preprocessing | `clip-reid-stage2-cls-proj-v1` (256×128 RGB, mean=0.5, std=0.5, L2-norm concat CLS+proj = 1280-d) |
| Threshold policy YAML | `configs/experiments/clipreid_epoch5_thresholds.yaml` (`c7161f37f8639d0cef9ef48c0d3fdd162a41ee5ab5a6ea943532ef1afbf3754a`) |
| Candidate policy identity | `epoch5-conservative-v1:7408dd347730df76554b9da7b179c49b23ca93013571e69a8b19f64379f840f5` (`min_score=0.970`, `margin=0.010`, `review_min_score=0.880`, `auto_link_enabled=false`) |
| Frozen policy parameters | `frozen-default-v1` (`min_score=0.850`, `margin=0.010`, `review_min_score=0.800`, `auto_link_enabled=true`) |
| Held-out manifest (`sequence_1_heldout.csv`) | `7f18c5e12608e92814f30caac6db5e7c8dd2917ea8209b6f685679e0454bf351` (`696` rows, `48` PIDs, cameras `0–7`, frames `9650–11310`, `538` source JPEGs) |
| Primary train/val manifest (`development.csv`) | `e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38` |
| Optional expanded manifest (`train_candidates.filtered.csv`) | `6101d7472bcb63deb73015753932290cf4bb8e3703053c4d8620b582bb0fc523` |
| Faculty manifest (`sequence_1_faculty.csv`, **PIDs only**) | `80c74d02336ce6003ba5efedb80761e367f0e36fd19ec0c52a2cd85b40c30f38` |

## 3. Query, Gallery, and Exclusion Rules

- Every row in `sequence_1_heldout.csv` preserves its pre-assigned `role` (`query` = `232`, `gallery` = `464`).
- Crop extraction: open each source JPEG read-only, convert to RGB, crop `[x, y, x + w, y + h]`, save lossless PNG under gitignored `artifacts/epoch5_phase6a/crops/`. Verify bounds strictly satisfy `0 <= x < x+w <= W` and `0 <= y < y+h <= H`.
- **Same-camera exclusion:** For each query `(pid, camera)`, exclude **all** gallery entries with `gallery.camera == query.camera` before ranking, CMC, AP, MRR, and threshold acceptance scoring (exact `app.reid.metrics.retrieval()` rule).
- **Queries lacking cross-camera positives:** Verified during the pre-scoring integrity audit. If any query lacks a valid cross-camera positive, it is logged as an exclusion and reported separately — scoring stops if unexpected structural corruption or identity leakage is found.
- **Distance metric:** Cosine similarity `cos(q, g) = q · g` on unit-norm `1280`-d `float32` vectors, with stable descending argsort (`kind="stable"`). Unit-interval score `score = (clip(cos, -1, 1) + 1) / 2` for threshold policy classification only.
- **Deterministic execution:** CPU-only `.venv-worker`, PyTorch `inference_mode()`, sequential execution (`frozen` first, memory released, then `epoch5` in a separate subprocess), batch size `16`.

## 4. Integrity and Leakage Audit (Must Pass Before Scoring)

Stop before scoring and report if any material issue is found:
1. Held-out PIDs must be **strictly disjoint** from: `train` (`301`), `validation` (`42`), optional `expanded` (`1,127`), and reserved `faculty` (`10`, PIDs only).
2. Report any PID or frame overlap with Phase 4/5 exploratory fixtures (`pilot_2cam.json`, `expansion_8cam.json` — note both are from frames `7800–9599` so expected overlap is `0`).
3. Verify all `538` source JPEGs exist and decode, all `696` bounding boxes are valid and inside image dimensions, zero invalid labels, zero duplicate `(role, pid, camera, frame, x, y, w, h)` rows, zero exact crop-hash duplicates shared across `query`/`gallery` or matching `development.csv` SHA-256 hashes, and every query has at least one cross-camera positive.
4. Report any exact duplicate crop hashes within the held-out set itself and any single-camera identities.

## 5. Locked Metrics and Uncertainty Estimation

- **Retrieval metrics:** Rank-1, Rank-5, Rank-10, mAP, MRR, CMC ranks `1..20`, per-camera, per-camera-pair `(query_cam -> positive_cam)` Rank-1/mAP, per-identity Rank-1/mAP.
- **Paired comparisons:** Queries corrected by Epoch 5, regressed by Epoch 5, correct under both, incorrect under both; per-identity wins, ties, and losses (based on per-identity Rank-1 and mean AP).
- **Uncertainty estimation:** **Identity-grouped nonparametric bootstrap**, `10,000` resamples, RNG seed `42`, resampling the `48` whole identities with replacement (keeping all queries of a sampled identity together). Report 2.5th–97.5th percentile 95% CIs for each model's Rank-1, Rank-5, Rank-10, mAP, MRR, and paired `(Epoch 5 - Frozen)` differences.
- **Frozen-threshold acceptance analysis (NO recalibration):**
  - Classify each query's top-1 cross-camera match using `app.association.policy.classify_confidence()`.
  - Report **both** identity-aware runner-up margin (next best gallery crop of a **different** PID, matching Phase 5A) and naive raw rank-2 margin for transparency.
  - Metrics: simulated high-confidence eligibility coverage, medium-confidence review coverage, low-confidence rejection coverage, precision/recall/F1 at simulated auto-accept threshold, wrong identity acceptance rate (query-level), and rejection rate.
  - **Explicit caveat:** Because Epoch 5 operates with `auto_link_enabled=false`, "high-confidence" counts represent **simulated eligibility**, not active automatic linking. Because every M17b query has a cross-camera positive, **open-set absent-person rejection is NOT available** on this manifest and will not be fabricated.

## 6. Decision Criteria (Pre-Registered)

- **`GO TO PHASE 6B`** if Epoch 5 beats Frozen meaningfully on held-out Rank-1 and mAP (paired 95% CI strictly > 0), shows zero material identity leakage or integrity failures, and frozen `epoch5-conservative-v1` keeps simulated wrong-accept rate no worse than Frozen (or lower) with review-only enforcement preserved.
- **`CONDITIONAL GO TO PHASE 6B`** if Epoch 5 beats Frozen substantially (CI > 0) with acceptable validation-to-test behavior, but exhibits notable camera-pair weakness, slight false-accept regression, or open questions requiring targeted review before release.
- **`HOLD FOR INVESTIGATION`** if leakage/corruption occurs, Epoch 5 fails to beat Frozen meaningfully, or severe unexplained generalization/false-match failure appears.
