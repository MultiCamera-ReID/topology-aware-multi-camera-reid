# Map-aware search and identity decisions

Open a person in **Search** or on the camera grid. **Match evidence** shows both
ranks for every recorded cross-camera candidate. Switch the sort order, page
through the list or choose a saved map revision. Expand a row to see raw cosine,
the normalized appearance score, signed adjacency and timing contributions,
direction, timing bounds, the original decision and group membership. The
original graph, track and encoder identifiers appear in **Ranking provenance**.
The archived top ten lists and full decision log remain available.

* Appearance is (1 + cosine) / 2. Scores and bands describe evidence, not
  identity probabilities. No calibrated percentage is available.
* The server scores the same pairs before sorting and paging. Missing routes
  retain the appearance score for review. Exclusions sort last. No graph-based
  pruning is enabled. Timings separate database lookup from ranking and exclude
  network and rendering time.
* The SCOUT timing model uses the difference between track midpoints. Manual
  rules use the gap between visits. Changes to a map can be previewed before
  reassociation. Original person numbers stay fixed. A separate association
  review supplies the revised memberships. Earlier revisions retain their
  original policy and may lack individual review actions.
* Anchored description and combined image/text search have a separate timing
  toggle. A supported route adds 0.003 within the existing result band. The
  toggle cannot promote a rejected hit to the accepted band. An uploaded
  image alone has no known location or observation time.

## Linking policy

New combined associations and new route reviews use `route-supported-v1`.
The existing score floor of 0.85 and runner-up margin of 0.01 are engineering
heuristics. Neither is a calibrated probability. Require mutual best match,
reliable time, a supported direction, and no incompatible overlapping sightings.
High-uncertainty estimates remain review-only. Test every cross-camera pair in
the proposed group for conflicts, weak scores and competing matches before
merging. Repeated synchronized ground evidence can resolve separate visits
after checking simultaneous rivals. Same-camera overlaps remain forbidden.
The verifier checks groups and reconstructs the accepted links. Existing
recordings are immutable. Manual identity merge and split remain disabled.

## Development experiment

From the repository root with the main environment active, run

```powershell
python -m scripts.evaluation.calibrate_links --data artifacts/scout
```

The [recorded report](../../archive/project-history/reports/scout_product_review_metrics.json) identifies the frozen graph, feature
cache, identity split, coefficients and timings. This exploratory experiment
uses annotated SCOUT validation views as development data. It uses no sealed
test footage. Hash-sort the 42 identities and alternate them between fitting
and evaluation. Construct pairs within each half. Fit a regularized logistic
model on eligible pairs using scaled appearance and map score adjustment.
Evaluate ten equal-width probability bins on eligible pairs. Threshold metrics
count gated positives as misses. False merges here are incorrectly linked
cross-camera pairs. The group evaluation includes indirect links.

| Held-out result | Value |
| --- | --- |
| Identities / views / cross-camera pairs | 21 / 111 / 5,377 |
| Positive pairs lost to hard route exclusions | 0 of 315 |
| Directed positive hits in the top ten, appearance / map | 402 / 462 |
| Directed hits lost / gained after reranking | 43 / 103 |
| Expected calibration error / Brier score | 0.0206 / 0.0420 |
| Proposed 0.85 review and 0.90 automatic thresholds | Both selected zero pairs |
| Missed positives at either proposed threshold | 315, precision undefined |
| Engineering groups, true / false / missed pairs | 54 / 3 / 261 |
| Engineering precision / recall | 94.7% / 17.1% |

Top-ten hits count both query directions. The local batch measurement was
0.435 ms per view for appearance with 0.403 ms additional map work. Live
requests also fetch the recording and decision archive. These are local
measurements, not service targets.

**Limitations.** The conservative group rule fragments many real identities.
A low aggregate calibration error on imbalanced pairs does not validate the
upper tail. Neither proposed probability threshold is deployed. The split
shares a site and camera network, and annotated views differ from detected
tracks. Policy iterations used this development set. Independent recordings
with labeled tracks and representative hard negatives are needed before
deploying confidence percentages or using graph pruning.
