# Phase 6.1 · Identity accuracy and failure analysis

**Keep Phase 6 as the default.** The best experimental assignment F1 rose from 15.04% to 16.60% while cross-camera pair precision fell from 72.74% to 55.55%. The accuracy targets remain unmet. Both new methods are available for private review. Phase 7 work has not started.

## Controlled experiment

We kept the [Phase 5.2](full_tracking_validation.md) tracks, detections, frozen vectors, validation labels and camera graph. We did not retrain, change the crop gate, sweep thresholds or use the reserved partitions. These are exploratory measurements on the same validation window. All five [Phase 6](global_identity_resolution.md) controls reproduced their original memberships and metrics exactly. The new experiment adds three variants.

1. **Feasible** removes incompatible intervals before choosing the best match. An impossible rival can otherwise prevent a valid direct match.
2. **Represented** also checks ground proximity in synchronized views. Both tracks must have a descriptor. The other 631 tracks stay in the evaluation as singletons.
3. **Combined** additionally allows repeated geometric evidence when either descriptor is missing. This experiment has a separate output directory. Its original control corresponds to the previous combined method.

Ground estimates use the Phase 4 calibration and ground mesh verified by SHA-256. Project sampled ground vertices through each camera, then find the nearest projection to the bottom centre of each box. Skip boxes that cross the image sides or bottom, or whose projection residual exceeds half their width. This approximation can be unreliable for occluded feet and distant people.

Use equal frame indices, a maximum timestamp difference of one nominal frame (100 ms), and at least three distinct synchronized timestamps on each side. Use the median XY distance in metres. Repeated timestamps cannot vote twice. With enough samples, require a known overlapping route. A represented pair must also pass the appearance floor and timing filters. The spatial score is exp(-0.5 times the squared distance divided by the squared Phase 4 spatial tolerance). Apply the existing 0.85 floor and 0.01 lead. Scores are uncalibrated. Competing spatial matches are checked in both directions against simultaneous alternatives. A later disjoint fragment may link to the same continuing track. Each merge still checks the entire component. Without sufficient samples, use feasible Phase 6 matching for represented tracks only.

## Results

The audit checked 788,661 candidate records, including 52,109 new pairs with missing appearance evidence. There were 113,622 pairs with sufficient timestamp support before the geometric checks. All 1,939 tracks were assigned exactly once in each variant. Shuffling the tracks with fixed spatial evidence reproduced all eight partitions.

| Method | Pair precision | Pair recall | Pair F1 | Assignment F1 | Purity | Completeness | Consistency |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 72.74% | 1.13% | 2.22% | 15.04% | 70.27% | 11.33% | 33.90% |
| Feasible | 69.19% | 1.14% | 2.25% | 15.09% | 69.87% | 11.35% | 31.71% |
| Represented | 55.55% | 1.91% | 3.68% | 16.60% | 67.74% | 12.70% | 23.44% |
| Combined | 50.87% | 1.76% | 3.41% | 16.26% | 67.58% | 12.44% | 23.53% |

| Method | Groups | Linked journeys | Mixed groups | Split people | Correct boxes after optimal mapping |
|---|---:|---:|---:|---:|---:|
| Original | 1763 | 118 | 277 | 91 | 40802 |
| Feasible | 1752 | 123 | 276 | 91 | 40937 |
| Represented | 1606 | 192 | 256 | 87 | 45029 |
| Combined | 1565 | 221 | 261 | 87 | 44110 |

The represented variant improved pair F1 by 36.18 percentage points on cameras 1 and 2 and 20.59 on 5 and 7. It lost 4.00 on 1 and 5, 3.48 on 2 and 5 and 2.21 on 6 and 7. It corrected 114 cross-camera track pairs and regressed 103. Another 264 changes had mixed or missing evidence. The two example failures from Phase 6 persisted in the combined run. Counts of mixed groups can decline when mixed tracks join one another. Use precision and consistency alongside them.

## Failure analysis

- Of 489 person-camera groups with matched boxes, 308 spanned multiple local tracks. The 276 mixed tracks contain 6,787 matched boxes outside their dominant reference person.
- The evaluator matched 122,248 of 161,273 predicted boxes against 381,238 references. With these fixed matches, even perfect per-box assignments could score at most 45.07% assignment F1. Keeping each track intact reduces the upper bound to 42.57%, calculated as twice the sum of per-track dominant matches divided by all predicted plus reference boxes. These are optimistic bounds, not measured scores.
- Among 631 excluded tracks, 349 failed height alone, 276 failed both dimensions and six failed width alone. They contained 31,097 tracked boxes and 15,553 reference matches. Descriptor coverage remains unchanged.
- Spatial-only links involved 58 previously unrepresented tracks. Of 46 direct spatial-only links, 13 were supported by unique matching references, six contradicted them and 27 were uncertain. No appearance vector was synthesized. The added links also changed competing matches and reduced assignment F1 relative to requiring descriptors.
- Prioritize recovery of missed small people and reducing local ID switches before expecting association alone to reach the target. Retain the unchanged baseline and the two experiments separately.

## Inspect and reproduce

Open the local viewers from the repository root. Search under All for c0-t287 and c4-t533 to review a correction in the represented method. Compare c0-t254 and c6-t1367 for a regression. The second viewer includes a filter for links without appearance.

```powershell
Start-Process .\artifacts\phase61\represented.html
Start-Process .\artifacts\phase61\review.html
```

Use the locked main environment, the verified Phase 6 artifacts and a fresh output directory. Keep all artifacts local.

```powershell
$py = '.venv-main/Scripts/python.exe'
$root = 'G:/SCOUT_DATASET/scout'
$out = 'artifacts/phase61_repeat'
& $py -m scripts.processing.associate --output $out --spatial-root $root --replay
& $py -m scripts.processing.verify_association $out
& $py -m scripts.evaluation.view_journeys $out
& $py -m scripts.evaluation.view_journeys $out --represented
& $py -m scripts.processing.verify_association $out --represented
& $py -m scripts.evaluation.evaluate_identity --mode automatic --association $out --root $root --output "$out/automatic"
& $py -m scripts.evaluation.compare_associations artifacts/phase6 $out
& $py -m pytest tests/unit/test_topology_replay.py -q
```

The automatic report contains per-camera-pair counts, crop groups, bounds, direct link evidence and variant differences. The comparison command rejects changed inputs, labels, membership controls or unreplayed runs. Both viewer exports were audited against the accepted links and tested in Chrome. The annotated pilot lacks the dense automatic box sequences required by this method and retains its Phase 6 results.
