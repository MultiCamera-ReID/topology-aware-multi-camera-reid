# CLIP-ReID Epoch 5 — Phase 6B Sequence 2 Evaluation Report

**Recommendation:** **`CONDITIONAL GO TO PHASE 6C`**

On the locked Sequence 2 separate-sequence weak-reference benchmark (`2,631` crops across **all `22` available cameras**, `637` closed-set queries, `1,874` gallery crops incl. `600` distractors, `220` closed-set PIDs, and `120` simulated absent-person queries from `60` disjoint PIDs), Epoch 5 outperformed Frozen by **`+27.00 pp` Rank-1** (**`5.1×`**, 95% identity-bootstrap CI **`[+22.74, +31.26] pp`**) and **`+20.63 pp` mAP** (**`5.8×`**, 95% CI **`[+17.91, +23.41] pp`**), reducing operational wrong-accepts by **`15×`** (`90 → 6` of `637`) and simulated open-set absent FAR by **`15×`** (`15 → 1` of `120`). The improvement extends to all **`17` unseen cameras (`8–24`)** (`5.62% → 31.59%` R1, `3.54% → 21.71%` mAP). **However**, operational precision at the frozen `epoch5-conservative-v1` threshold is **`68.42%`** (`6/19`, NOT `100%`) at only **`2.98%`** high-confidence coverage on this noisy 22-camera subset — proving that **`auto_link_enabled=false` (review-only) must remain enforced**, and that manually verified Sequence 2 system cases remain necessary before promotion.

- **Pre-evaluation protocol lock commit:** `9ed1b4f` ([CLIPREID_EPOCH5_PHASE6B_PROTOCOL.md](CLIPREID_EPOCH5_PHASE6B_PROTOCOL.md))
- **Evaluation script:** [evaluate_epoch5_sequence2.py](../../scripts/evaluation/evaluate_epoch5_sequence2.py)
- **Private outputs (gitignored):** `artifacts/epoch5_phase6b/` (`protocol_lock.json`, `audit.json`, `manifest.json`, `embeddings_frozen.npy`, `embeddings_epoch5.npy`, `rankings_*.json`, `metrics.json`, `failure_cases.json`)
- **Unchanged:** Phase 6A results (`3940966`), model weights, frozen thresholds, `ARCHIVE_REID_MODEL=base` default, `auto_link_enabled=false`, and reserved faculty identities (never accessed).

## 1. Dataset Inventory, Provenance & Audit

- **Source manifest:** `sequence_2_weak_reference.csv` (SHA-256 `ef47590968d0c5077b2ada99c30e0c5bd8ffabb99ce8119d03c908bc71c7aabd`, `114,244` rows, `3,555` PIDs, `22` cameras `[0, 2, 5–24]`, frames `0–10485`, `22/22` read-only ZIPs totaling `2,647.8 MB`).
- **Provenance:** Automatically generated weak-reference labels (MOT/raw projections). **No independently reviewed Sequence 2 system case sheet is present locally.** Identities are strictly scoped by sequence (`sequence_2:<pid>`); numeric equality with Sequence 1 PIDs implies no verified identity match.
- **Locked subset audit (`seed=20261231`, direct read-only ZIP streaming):**
  - Total items: **`2,631`** (`637` closed-set queries, `1,274` closed-set gallery, `600` single-camera distractor gallery from `200` disjoint PIDs, `120` absent queries from `60` disjoint PIDs).
  - All **`22`** cameras covered (`11–61` closed-set PIDs/camera); time strata balanced (`71` early / `72` mid / `77` late PIDs).
  - Crop size p10/p50/p90: height `[66, 111, 329]` px, width `[34, 66, 213]` px.
  - **`0`** missing ZIP members, **`0`** SHA-256 mismatches, **`0`** duplicate hashes, **`0`** overlap with `development.csv`, **`0`** bad boxes/timestamps, PID groups strictly disjoint (`audit_pass: true`).

## 2. Main Comparison Table (Closed-Set + Operational Policy + Open-Set)

All retrieval metrics exclude same-camera gallery candidates (`1,874` total gallery incl. `600` distractors). Operational metrics use **only observable raw rank-2 margin** (no ground-truth IDs used in decisions). Thresholds are unchanged from Phase 5A (`epoch5-conservative-v1` vs `frozen-default-v1`).

| Metric | Frozen (`base`) | Epoch 5 (`0e3ab08e...`) | Difference |
|---|---:|---:|---:|
| **Rank-1** | `6.59%` | **`33.59%`** | **`+27.00 pp`** |
| **Rank-5** | `15.07%` | **`51.02%`** | **`+35.95 pp`** |
| **Rank-10** | `19.78%` | **`54.79%`** | **`+35.01 pp`** |
| **mAP** | `4.28%` | **`24.91%`** | **`+20.63 pp`** |
| **MRR** | `11.34%` | **`41.65%`** | **`+30.31 pp`** |
| **Operational precision** (no GT) | `12.62%` | **`68.42%`** | **`+55.80 pp`** |
| **Operational recall** (no GT) | `2.04%` (`13/637`) | `2.04%` (`13/637`) | `0.00 pp` |
| **High-confidence coverage** | `16.17%` (`103/637`) | `2.98%` (`19/637`) | `-13.19 pp` |
| **Wrong acceptance** (query-level) | `90/637 (14.13%)` | **`6/637 (0.94%)`** | **`-13.19 pp`** |
| **Absent false acceptance** (`n=120`) | `15/120 (12.50%)` | **`1/120 (0.83%)`** | **`-11.67 pp`** |
| **Review coverage** (`medium`) | `534/637 (83.83%)` | `618/637 (97.02%)` | `+13.19 pp` |
| **Inference latency** (CPU batch 16) | `328.14 ms/crop` (`3.05/s`) | `408.73 ms/crop` (`2.45/s`) | `+80.59 ms/crop` |
| **Peak RSS** (single process) | `1,151.6 MiB` | `1,151.9 MiB` | `+0.3 MiB` |

*Model load:* Frozen `7.31 s`, Epoch 5 `7.07 s`. Total encode: Frozen `863.34 s` (`14m39s`), Epoch 5 `1,075.36 s` (`18m14s`). Embedding norms: `[1.0, 1.0]` for both.

## 3. Statistical Uncertainty & Paired Comparisons

Identity-grouped bootstrap (`10,000` resamples, seed `42`, `220` closed-set identities):

| Metric | Frozen 95% CI | Epoch 5 95% CI | Paired Diff (`Epoch 5 − Frozen`) 95% CI |
|---|---|---|---|
| **Rank-1** | `[4.77%, 8.58%]` | `[29.39%, 37.90%]` | **`[+22.74, +31.26] pp`** |
| **Rank-5** | `[12.26%, 18.07%]` | `[46.49%, 55.47%]` | **`[+31.18, +40.58] pp`** |
| **Rank-10** | `[16.67%, 22.98%]` | `[50.31%, 59.20%]` | **`[+30.14, +39.69] pp`** |
| **mAP** | `[3.52%, 5.13%]` | `[22.03%, 27.89%]` | **`[+17.91, +23.41] pp`** |
| **MRR** | `[9.34%, 13.52%]` | `[37.60%, 45.72%]` | **`[+26.32, +34.33] pp`** |

- **Paired queries (`n=637`):** **`182` corrected**, **`10` regressed**, `32` both correct, `413` both incorrect.
- **Per-identity W/T/L (`n=220`):** Rank-1 **`111 / 102 / 7`**, mAP **`194 / 0 / 26`**.

## 4. Operational Confidence Policy vs Oracle Diagnostic & Open-Set

| Policy Variant (`epoch5-conservative-v1`) | TP | FP (Wrong) | Precision | High Coverage | Review Coverage |
|---|---:|---:|---:|---:|---:|
| **Operational (observable raw rank-2, no GT)** | `13` | `6` | **`68.42%`** | `2.98%` (`19/637`) | `97.02%` (`618/637`) |
| *Oracle identity-aware margin (diagnostic only)* | `21` | `7` | *`75.00%`* | *`4.40%` (`28/637`)* | *`95.60%` (`609/637`)* |

- **Same-PID runner-up suppression:** Among `103` Epoch 5 top-1 candidates with `score >= 0.970`, **`12` (`11.65%`)** were suppressed from `high` solely because rank 2 was another crop of the same identity (Frozen: `26/637`, `4.08%`).
- **Simulated open-set absent-person (`120` queries, `60` disjoint PIDs excluded from gallery, operational policy):**
  - Frozen: **`15/120` (`FAR = 12.50%`, Wilson 95% CI `[7.72%, 19.60%]`)**, `14/60` absent PIDs false-accepted.
  - Epoch 5: **`1/120` (`FAR = 0.83%`, Wilson 95% CI `[0.15%, 4.57%]`)**, `1/60` absent PID false-accepted, **`119/120` (`99.17%`)** routed to `medium` review.
  - *Caveat:* Because Sequence 2 labels are automatic, simulated gallery exclusion cannot guarantee a visually identical person is absent from distractors under a different fragmented ID.
- **Wrong high-confidence cases (`6` Epoch 5):** Top-1 scores ranged `0.9714–0.9812`. Two placed the labeled positive at rank `106` and `424` (potential weak-label mismatches or severe appearance collisions; unverified without manual crop inspection). Full details remain private in `artifacts/epoch5_phase6b/failure_cases.json`.

## 5. Generalization Across 22 Cameras & Destination-Only Pairs

| Camera Subset | Queries | Frozen R1 / mAP | Epoch 5 R1 / mAP | Gain (R1 / mAP) |
|---|---:|---:|---:|---:|
| Seq 1-seen cameras (`0, 2, 5, 6, 7`) | `121` | `10.74%` / `7.42%` | **`42.15%` / `38.52%`** | `+31.41 pp` / `+31.10 pp` |
| **Seq 2-new cameras (`8–24`, `17` cams)** | `516` | `5.62%` / `3.54%` | **`31.59%` / `21.71%`** | **`+25.97 pp` / `+18.17 pp`** |

- **`21/22`** cameras strictly improved on Rank-1 (`cam 24` tied at `17.6%` R1 while mAP rose `8.9% → 21.4%`). Even the `7` cameras where Frozen scored **`0.00%`** Rank-1 (`12, 13, 14, 16, 17, 21, 23`) reached `15.0%–52.6%` under Epoch 5.
- **True destination-camera-only pairs (`q >= 5`, dst-only gallery):**
  - *Hardest:* `12→9` (`q=17, g=170`, `17.6%` R1 / `22.9%` mAP), `21→19` (`q=11, g=72`, `18.2%` / `21.6%`), `12→11` (`q=24, g=171`, `20.8%` / `20.6%`), `15→14` (`q=23, g=71`, `21.7%` / `24.7%`), `8→12` (`q=18, g=126`, `22.2%` / `26.4%`).
  - *Strongest:* `24→23` (`q=10, g=31`, `80.0%` R1 / `76.2%` mAP), `7→6` (`q=32, g=87`, `65.6%` / `68.9%`), `10→9` (`q=46, g=170`, `65.2%` / `62.0%`), `9→10` (`q=46, g=158`, `63.0%` / `59.5%`).

## 6. Answers to Required Questions

1. **Does Epoch 5 outperform Frozen on Sequence 2?** Yes, decisively (`5.1×` Rank-1, `5.8×` mAP, 95% CIs far above zero).
2. **Does the improvement extend to additional cameras?** Yes: all `17` unseen cameras (`8–24`) improved (`5.62% → 31.59%` R1, `3.54% → 21.71%` mAP).
3. **Which cameras and pairs remain difficult?** Cameras `12, 13, 15, 16, 20, 22, 24` (`15.0%–20.6%` R1) and destination-only pairs `12→9`, `21→19`, `12→11`, `15→14`.
4. **How reliable are the labels?** Weak automatic labels only (no manual verification); two high-score misses (`rank 106` & `424`) warrant manual review before drawing absolute error-rate conclusions.
5. **Performance gap vs Sequence 1:** Both Frozen (`37.07% → 6.59%`, `-82%` relative) and Epoch 5 (`95.69% → 33.59%`, `-65%` relative) dropped substantially because Sequence 2 has a **`4×` larger gallery (`1,874` vs `464`)**, **`17` unseen cameras**, `600` distractors, and weak labels — **not** evidence that Epoch 5 overfit worse than Frozen.
6. **Does the confidence policy give useful coverage?** Only as a **conservative review-first filter**: it cuts wrong accepts `15×` (`90 → 6`) and absent FAR `15×` (`15 → 1`), but delivers only **`2.98%`** high-confidence coverage at **`68.42%`** operational precision (leaving `97.02%` for review).
7. **Is automatic linking justified?** **No.** Keep `auto_link_enabled=false` (review-only) for Epoch 5.
8. **What remains before final integration?** Manually reviewed Sequence 2 end-to-end system cases (with ByteTrack tracks + topology), browser UI review/undo walkthrough (`web/dist`), combined-branch regression with `projectV3`, and final PR/release decision keeping `base` default.

**Cleanup & Integrity Verified:** Temporary `artifacts/encoders` junction removed (`False`); `artifacts/replay05/registry/` intact (`model.json` 864 B, `visual.npz` 344,608,288 B).
