# Phase 6B.1 | Why did cross-camera retrieval accuracy fall?

**Decision: proceed to Phase 6C for operator review only.** Keep the frozen base as default, epoch 5 opt-in and `auto_link_enabled=false`. Defer further training until independently reviewed failures show what to fix. The large gallery makes retrieval harder, and a substantial gap remains when the number of competing identities and positive images is equal. The available evidence cannot separate appearance changes, crop quality, annotation errors and overfitting.

## What we reproduced

This exploratory analysis reuses the locked [6A](CLIPREID_EPOCH5_PHASE6A_REPORT.md) and [6B](CLIPREID_EPOCH5_PHASE6B_REPORT.md) embeddings. The reference scores below use all eligible gallery crops from other cameras. Rank-1 counts queries whose highest-scoring candidate has the annotated identity. mAP averages precision at the ranks of all annotated matches, first within each query and then across queries.

| Benchmark | Closed IDs | Queries | Gallery | Median eligible / matching | Frozen Rank-1 / mAP | Epoch 5 Rank-1 / mAP |
|---|---:|---:|---:|---:|---:|---:|
| Sequence 1 held-out, 8 cameras | 48 | 232 | 464 | 402 / 14 | 37.07% / 21.70% | 95.69% / 90.59% |
| Sequence 2, 22 cameras | 220 | 637 | 1,874 | 1,772 / 4 | 6.59% / 4.28% | 33.59% / 24.91% |

Sequence 1 holds out identities within the development camera range. Sequence 2 uses weak automatic annotations, includes 600 distractor crops from 200 additional IDs, and has 120 separate simulated absent queries excluded from closed-set scores. Both encoders lost accuracy. Epoch 5 still retrieved 214/637 at Rank-1 versus 42/637 frozen on Sequence 2. Its 27.00 percentage point gain supports retaining it as a candidate. The 62.10 point drop between sequences limits any claim of generalization.

## Controlled comparisons

| Gallery condition | Seq 1 frozen | Seq 1 epoch 5 | Seq 2 frozen | Seq 2 epoch 5 |
|---|---:|---:|---:|---:|
| Omit dedicated distractors | 37.07% | 95.69% | 8.48% | 37.83% |
| All matches plus 300 random negative crops | 40.71% | 96.18% | 14.27% | 47.74% |
| One match plus one crop from each of 40 other closed IDs | 21.83% | 89.52% | 11.22% | 38.91% |

- Removing dedicated distractors recovered 27 additional epoch 5 hits. Keeping every eligible match and sampling negatives to exactly 464 eligible candidates yielded 44.58% expected Rank-1 on Sequence 2. Sequence 1 has 464 total before filtering. These interventions overlap and their effects cannot be added.
- For uniform negative crops sampled without replacement the exact hit probability is C(N-B,k) / C(N,k), where B of N negatives outrank the best match and k are drawn. Stable gallery order resolves ties.
- The 41-candidate experiment draws a random eligible match, then samples 40 distinct competing identities uniformly and a random eligible crop per identity. Both models use identical draws, 200 per query, seed 6101 plus query index. A hit requires a strictly higher score than all competitors. Epoch 5's 95% intervals are 85.23-93.21% and 35.57-42.25%, respectively. The remaining 50.61 point gap includes different subjects, views, cameras and annotation reliability. Even against just one random competing identity the match won 99.05% versus 79.49% of draws.
- Intervals are percentile estimates from 5,000 query-identity bootstrap draws, retaining all queries of each sampled identity. They condition on the fixed galleries and sampling results. They omit uncertainty from camera selection and errors in labels.

## What else changed?

**Camera coverage.** In the full Sequence 2 gallery, queries from camera IDs in the 0-7 range achieved 42.15% (121 queries) versus 31.59% for 8-24 (516). Restricting both sides to the same range yielded 49.17% (120) and 33.14% (516). Only one query in the lower range had a labelled positive in the higher range and three in the reverse direction. Camera numbers alone do not verify physical camera equivalence. Neither these cohorts nor the four directional queries isolate a camera effect.

**Frame selection.** The official Sequence 2 query is the earliest of three selected crops per annotated identity and camera. Replacing it with the middle or last yielded 34.85% or 36.11% Rank-1. Averaging the three embeddings and normalizing yielded 37.36% Rank-1 and 29.40% mAP. The paired gain was 3.77 points (95% interval 0.00-7.74). Same-camera crops remained excluded from retrieval. This uses known identity groups. Actual tracker errors could erase the gain.

**Visibility.** A single visual screen of shuffled thumbnails sampled without replacement (100 queries per sequence, seed 6199, no scores displayed) flagged 2/100 and 10/100 respectively with no clearly discernible person. Partial people were left unflagged. All ten flagged Sequence 2 queries missed Rank-1. This subjective visibility check does not establish mislabelling or a corrected accuracy. No examples were excluded. All 2,631 Sequence 2 boxes matched source annotations, and the prior drive audit verified crop pixels against the same manifest. Correct extraction can still reproduce a bad annotation.

**Simple quality indicators.** With at least half the query box covered by one other annotated box, 138/412 queries succeeded versus 76/225 below that cutoff. Box intersection cannot measure actual visibility. Rank-1 by query height was 36.92% below 82 pixels, 32.23% at 82-183 and 31.60% above 183. These unadjusted groups provide little support for a simple size or overlap filter.

## Next verification and limitations

The operational score and margin gate (0.94 and 0.02) flagged 19/637, with six wrong by the annotations. Phase 6B also recorded one high-confidence result among 120 simulated absent queries. Keep human confirmation mandatory.

1. For independent review, copy the private blank CSV before editing. Review the six shuffled panels with the answer key withheld. They include all six high-confidence errors and 30 randomly sampled other errors. Record unusable crops and uncertain identities separately. Use source context where authorized. This error-enriched set cannot estimate population label accuracy. Independent adjudication remains open.
2. In Phase 6C exercise two-camera tracking, topology, browser review, rejection and undo. Record wrong links, missed links and absent cases. Check actual track quality before considering multi-frame aggregation. Defer the full 22-camera operational exercise until after integration.
3. Include these limitations in 6D. If reviewed, usable tracks still show systematic errors, design a separate development split and fresh holdout before further training. Preserve the current scores and reserved demonstration identities.

## Reproduction

Run `python -m scripts.evaluation.diagnose_epoch5_gap` from the experimental worktree with NumPy, Pillow, both private benchmark directories, the drive audit, and the local SCOUT preservation and MOT files. The script checks manifest structure, source audit, unit vectors, encoder and preprocessing consistency, every first-hit rank, aggregate Rank-1 and mAP, and epoch 5 operational tier agreement on Sequence 2. It writes only under ignored `artifacts/epoch5_phase6b1/`. The summary includes vector and manifest hashes. The optional private `screen_flags.json` stores one-based row numbers under `no_clear_person` and the SHA-256 of the shuffled key under `key_sha256`. Reruns regenerate panels and the blank template. Keep images, keys, individual results and review notes private.
