# Phase 6B.2 | Cross-camera transfer and error diagnosis

**Proceed to a review-only Phase 6C pilot. Independent identity review remains open.** Epoch 5 improved retrieval in all four samples. The drop appears even within Sequence 1 outside the original camera range. The strongest lead is the difference between the original fully annotated camera group and the three automatically annotated groups. Camera, label provenance, time, subjects and crop selection change together. This experiment cannot assign a causal share to any one of them.

## Scope and safeguards

This post-hoc study supplements the locked [6A](CLIPREID_EPOCH5_PHASE6A_REPORT.md), [6B](CLIPREID_EPOCH5_PHASE6B_REPORT.md) and [6B.1](CLIPREID_EPOCH5_PHASE6B1_REPORT.md) results. Keep 33.59% Rank-1 and 24.91% mAP as the original Sequence 2 results. No refitting, threshold adjustment, re-labelling or changes to the runtime default occurred.

We selected 48 annotated identities with two different camera views in each group, one crop per view. Each direction is a query. For each of 96 queries we retained the single cross-camera positive and randomly selected 40 distinct other identities, one eligible cross-camera crop each. We averaged 500 draws per query with identical sampling for both models (seed 6202, query offset). A tie counts as a miss. We resampled the 48 identity pairs 5,000 times for percentile intervals with the sampled gallery fixed. These intervals omit label, gallery and camera selection uncertainty. The repeated draws are not independent subjects.

| Sequence and camera range | Cameras sampled | Frozen Rank-1 | Epoch 5 Rank-1 (95% interval) | Paired gain (95% interval), pp |
|---|---:|---:|---:|---:|
| 1, 0-7 | 8 | 26.60% | 87.57% (79.03-94.79) | +60.97 (47.72-73.30) |
| 1, 8-24 | 17 | 15.98% | 35.92% (24.30-48.29) | +19.94 (8.83-31.47) |
| 2, 0-7 | 5 | 15.57% | 41.60% (28.60-54.68) | +26.03 (14.59-38.35) |
| 2, 8-24 | 16 | 12.07% | 34.31% (21.97-47.25) | +22.24 (11.68-33.30) |

The original 6A and 6B query pools supply three groups. Sequence 2 uses 0, 2, 5, 6, 7 in the lower range and all higher IDs except 20 in this sample. Matching numeric camera IDs do not establish identical viewpoints. The Sequence 1 higher range uses random filtered candidate crops from the earlier development time window. We excluded all development, held-out and faculty IDs and checked crop hashes against development and both benchmarks. Only faculty IDs were used for exclusion. These 48 newly examined IDs belong to the possible expanded training pool. Reserve them if repeating this diagnostic or use a fresh holdout if they enter training. This is exploratory evidence within the same site.

## Checks on inputs and model behavior

- The pinned CLIP-ReID person configuration and application use RGB, 256 by 128 (height by width), and 0.5 per channel for both mean and standard deviation. An independent PIL bilinear resize and normalization agreed within 2e-7 absolute tolerance for all 112 inputs per encoder. Application inference concatenates the two CLS outputs and L2-normalizes the 1,280 features.
- We replayed four queries and four gallery crops per sequence for each encoder. All 32 vectors matched saved values exactly, including Sequence 2's ZIP inference path. No evidence of a preprocessing mismatch in this sample.
- All 96 new PNGs matched the preservation hashes. Of those, 92 also matched original JPEG hashes and decoded bounding-box pixels. Camera 16 lacked frames 1410, 2560, 6850 and 6965 on the attached drive. Restricting the query pairs to the 44 with both originals verified gave 14.53% frozen and 35.10% epoch 5, with the competitor pool held fixed.
- The [dataset split guide](../guides/scout_dataset_split.md) documents the distinct annotation sources. Pixel agreement checks extraction fidelity. It cannot verify the person assigned to a box.

## Embedding evidence

Mean epoch 5 cosine scores compare the annotated positive with the strongest of 40 competitors, averaged over draws. Separately, we allow same-camera candidates and find the nearest different annotated ID among the other 94 crops. The chance reference is the mean fraction from the query camera in that pool.

| Group in table order | Positive | Strongest competitor | Nearest other from same camera, frozen / epoch 5 | Chance |
|---|---:|---:|---:|---:|
| S1 lower | .898 | .815 | 27.08% / 16.67% | 14.36% |
| S1 higher | .782 | .834 | 22.92% / 8.33% | 6.63% |
| S2 lower | .818 | .855 | 44.79% / 42.71% | 20.70% |
| S2 higher | .792 | .831 | 23.96% / 17.71% | 9.06% |

Same-camera concentration persists particularly in Sequence 2's lower range. Scene content, subject mix and timing may contribute. The main retrieval score excludes same-camera matches. The private t-SNE plot connects labelled pairs and recolors the same coordinates by camera. Each model and cohort has its own projection. Use quantitative scores for comparisons.

## Visibility and independent review

A single exploratory visual screen covered 192 shuffled pairs without displayed model predictions. Flag a pair when at least one thumbnail shows no clearly discernible person. Partial people and ambiguous scenes may remain. The analysis below conditions on which pairs serve as queries and retains their original competition. It does not correct the benchmark.

| Group | Flagged pairs / 48 | Frozen on remaining pairs | Epoch 5 on remaining pairs |
|---|---:|---:|---:|
| S1 lower | 1 | 25.04% | 87.31% |
| S1 higher | 13 | 17.44% | 44.88% |
| S2 lower | 17 | 24.09% | 64.38% |
| S2 higher | 7 | 13.22% | 39.86% |

The largest change was in S2 lower, leaving only 31 pairs. This supports checking person visibility before further training. The remaining gap could include wrong cross-camera associations, viewpoint changes, occlusion or limited transfer. The screen cannot establish identity accuracy.

Two independent reviewers should each receive only the four private pair sheets and a copy of blank.csv. Record yes/no/uncertain for each side's usability and same/different/uncertain for the pair. Record occlusion, blur, lighting, truncation or multiple people under issue. Use authorized frame context for ambiguous cases and retain uncertainty when unresolved. Keep keys and scores hidden. The adjudicate task accepts only complete sheets tied to the same shuffled key and reports both-usable, both-same results separately. Competitor identities still need independent checks before claiming a gold-standard gallery. Do not infer a population error rate from this sample.

## Reproduction and decision

From the experimental worktree run python -m scripts.evaluation.audit_epoch5_transfer followed by one task at a time. Use the private worker environment for encode, analyze, panels, source and verified in that order. The source task reads SCOUT_IMAGES or G:/SCOUT_Extracted/scout/images. For visibility use the private flags.json containing key_sha and one-based empty_side case numbers. For adjudicate supply reviewer_1.csv and reviewer_2.csv. The plot task used scikit-learn 1.6.1, NumPy 1.26.4, Pillow 11.3.0 and Matplotlib 3.10.3 in an isolated environment. All outputs stay in ignored artifacts/epoch5_phase6b2/. Regenerating panels refreshes blank.csv.

Keep base as default and automatic linking disabled. In 6C compare real two-camera tracks, missed detections, usable crop selection, topology and reviewer actions against independent evidence. Record rejections, undo and absent cases. Defer the 22-camera operational rollout. Revisit training only if verified tracks remain weak. Include these conditional results and unresolved confounders in 6D.
