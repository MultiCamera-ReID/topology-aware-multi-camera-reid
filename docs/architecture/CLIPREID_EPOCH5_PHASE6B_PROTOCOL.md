# CLIP-ReID Epoch 5 — Phase 6B Locked Evaluation Protocol (Sequence 2)

**Status:** **LOCKED PRE-EVALUATION** (committed locally on `integration/clipreid-epoch5` **before** opening any Sequence 2 crop pixels or running inference).

No model weights, preprocessing transforms, threshold policies, subset selection rules, random seed, or scoring definitions may be changed after inspecting Sequence 2 scores.

## 1. Scope and Provenance Disclosures

- **Evaluation type:** **Secondary exploratory separate-sequence benchmark** within SCOUT (Sequence 2, `22` available cameras: `0, 2, 5–24`; `cam_1, cam_3, cam_4` absent from local release).
- **Label provenance:** Automatically generated MOT/raw-projected identity annotations (`sequence_2_weak_reference.csv`, weak reference — **not** manually verified ground truth). No independently reviewed Sequence 2 system case sheet is currently present locally.
- **Identity scoping:** Identities are strictly scoped by sequence (`sequence_2:<pid>`). Numeric PID equality with Sequence 1 implies **no** verified identity mapping. This test does **not** establish cross-site generalization or independently confirmed unseen-person claims.
- **Excluded / untouched:** All 10 reserved faculty demonstration identities, Phase 6A held-out results, model weights, original recordings/ZIPs, and `ARCHIVE_REID_MODEL=base` default. Operational `auto_link_enabled=false` remains unchanged for Epoch 5.

## 2. Locked Inputs and Checksums

| Asset | Expected Identity / SHA-256 |
|---|---|
| `sequence_2_weak_reference.csv` | `ef47590968d0c5077b2ada99c30e0c5bd8ffabb99ce8119d03c908bc71c7aabd` (`114,244` rows, `3,555` PIDs, `22` cams, frames `0–10485`) |
| `sequence_2_camera_scope.csv` | `d6ceca3563d41c969d199dfb8edc98f0eb2097a44aa948d3369531c117d4334b` |
| `development.csv` (hash-disjointness check) | `e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38` |
| `models/ViT-B-16.pt` | `5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f` |
| Control model (`base` / Frozen) | `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec` (`clip-reid-frozen-cls-proj-v1`) |
| Candidate model (Epoch 5) | `0e3ab08e2f66254b2c3c2b3831b696200b4097aab44135e9f8dbee2d78b5ee4e` (`clip-reid-stage2-cls-proj-v1`) |
| Candidate `visual.npz` | `9db6c8d357d225c470e1046166da44e392255aa4606e7174f853b36266a44feb` |
| Candidate `model.json` | `f07c23eccc292842228a52cc0e6b636c4b2c70c8499a9a0e37616a519dfed853` |
| Policy YAML | `configs/experiments/clipreid_epoch5_thresholds.yaml` (`c7161f37f8639d0cef9ef48c0d3fdd162a41ee5ab5a6ea943532ef1afbf3754a`) |
| Candidate policy (frozen, no tuning) | `epoch5-conservative-v1:7408dd347730df76554b9da7b179c49b23ca93013571e69a8b19f64379f840f5` (`min_score=0.970`, `margin=0.010`, `review_min_score=0.880`, `auto_link_enabled=false`) |
| Frozen policy (default) | `frozen-default-v1` (`min_score=0.850`, `margin=0.010`, `review_min_score=0.800`, `auto_link_enabled=true`) |

## 3. Predeclared Subset Selection (`seed = 20261231`)

To remain feasible on CPU with limited RAM and disk while covering all `22` cameras, time intervals, sizes, and distractors without inspecting either encoder's scores:

1. **Per-(PID, camera) crop selection:** From each eligible `(pid, camera)` with `>= 3` crops, pick `3` crops spanning its temporal span (earliest = `query`, middle and latest = `gallery` when in closed-set).
2. **Closed-set cross-camera PIDs (`220` PIDs):**
   - Cap each PID at `<= 4` cameras (prioritizing diversity across cameras via shuffled order with seed `20261231`).
   - First satisfy minimum coverage of **`>= 10` distinct PIDs per camera** across all `22` cameras (greedy rare-camera-first in deterministic shuffled order), then fill to **`220` PIDs** stratified across early (`0–3499`), mid (`3500–6999`), and late (`7000–10499`) frame strata.
   - Expected closed-set crops: `~2,000–2,600` (`~650–850` queries, `~1,300–1,700` gallery).
3. **Single-camera distractor PIDs (`200` disjoint PIDs):**
   - Randomly select `200` PIDs disjoint from closed-set; include **`1` camera × `3` crops = `600` gallery-only distractor crops** (spanning all 22 cameras).
4. **Simulated open-set absent PIDs (`60` disjoint PIDs):**
   - Randomly select `60` PIDs disjoint from both closed-set and distractors; take **`2` distinct cameras × `1` crop = `120` absent-person query crops**, strictly excluded from the gallery.
5. **Direct ZIP streaming (read-only):** Read selected PNG members directly from `%USERPROFILE%\SCOUT_local\preservation\evaluation_only\cam_*.zip` into memory via `ZipFile.read()` + `BytesIO`, verifying every member's SHA-256 digest against the manifest. Do **not** extract all `114,244` crops.
6. **Estimated runtime & storage:** `~2,700–3,300` unique crops → `~7–11 min` per encoder sequentially on CPU (`.venv-worker`, batch `16`), `~30–35 MiB` total `.npy` embeddings, `~1.0–1.2 GiB` peak single-process RAM.

## 4. Label Quality Audit

Before scoring, verify and log:
- Exact SHA-256 match of every selected PNG member against `sequence_2_weak_reference.csv`.
- Zero missing ZIP members, zero invalid boxes (`0 <= x < x+w <= 1920`, `0 <= y < y+h <= 1080`), zero invalid timestamps, zero tiny crops (`w<20` or `h<64`).
- Zero duplicate crop hashes within subset or overlapping `development.csv`.
- Strict PID disjointness between `closed_set`, `distractors`, and `open_set_absent`.
- Report height/width distributions, time-stratum coverage, and camera coverage.
- Acknowledge that automatic labels may contain ID switches or wrong cross-camera associations; **do not** silently alter labels based on model predictions.

## 5. Locked Evaluation Rules

- **Global closed-set retrieval:** Exclude all gallery candidates from `query.camera`. Gallery includes closed-set gallery **plus** `600` single-camera distractors (making it harder and more realistic than M17b's `464`-crop gallery). Compute Rank-1/5/10, mAP, MRR, CMC `1..20`, paired corrected/regressed/both-ok/both-wrong, per-identity W/T/L, and `10,000`-resample identity-grouped bootstrap 95% CIs (seed `42`).
- **True destination-camera pair retrieval:** For each ordered camera pair `(src, dst)` (`src != dst`), restrict queries to `q.camera == src` that have `>= 1` positive on `dst`, and restrict the gallery **strictly to `g.camera == dst`**. Never attribute global all-camera Rank-1 to individual camera pairs.
- **Practical confidence policy verification (NO ground-truth IDs in operational decisions!):**
  - **A. Raw retrieval ranking** (above).
  - **B. Operational confidence policy (primary):** Uses **only** observable `top1_score` and raw `rank-2` score (`elig[1]`) inside `classify_confidence()`. Zero GT identity labels used to choose the runner-up.
  - **C. Oracle identity-aware diagnostic (explicitly labelled `ORACLE`):** Uses GT PIDs to skip same-PID crops when selecting runner-up, solely to compare with Phase 6A and quantify `same_pid_suppression_rate` (how often multiple gallery crops of the same person suppress the naive crop-level margin).
- **Simulated open-set evaluation (separate from closed-set):**
  - Score the `120` absent queries (`60` distinct PIDs excluded from gallery) against the full cross-camera gallery using the **operational** (no-GT) policy.
  - Report high-confidence FAR, correct rejection rate, medium review rate, low rejection rate, and **Wilson 95% CIs** (both query-level and identity-cluster summary).
- **No threshold tuning:** Do **not** adjust `epoch5-conservative-v1` or `frozen-default-v1` on Sequence 2. Keep `auto_link_enabled=false`.
