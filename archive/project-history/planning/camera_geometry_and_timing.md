# Phase 4 · Camera geometry and timing

## Finding

Camera-pair timing gave the highest Rank-1 and mAP on the frozen validation views. Adding adjacency and a generic time window improved Rank-5 but reduced Rank-1. Carry timing forward as the primary candidate for video testing. Keep the alternatives for controlled comparison.

| Method | Rank-1 | Rank-5 | Rank-10 | mAP | Rejected / 30,398 |
|---|---:|---:|---:|---:|---:|
| Appearance | 74.33% | 88.24% | 93.05% | 54.79% | 0 |
| Generic time window | 74.33% | 88.24% | 93.05% | 54.87% | 258 |
| Adjacency | 68.45% | 90.91% | 97.33% | 51.95% | 0 |
| Pair timing | 80.75% | 95.72% | 97.86% | 65.96% | 2,720 |
| Combined | 79.14% | 97.86% | 97.86% | 64.25% | 2,978 |

SCOUT sequence 1, cameras 0–7, 42 validation IDs, 187 annotated views with three crops each. Each view queries all other-camera views. Ordered pairs count both directions. The frozen Phase 3 appearance matrix was recomputed from the same 561 cached embeddings. All 916 same-ID directed pairs survived each filter. Filtering occurs after scoring the full matrix in this experiment, so the rejection count does not establish a speedup.

Timing corrected 17 first results and regressed five. Combined corrected 20 and regressed 11. Adjacency alone corrected five and regressed 16. A fixed camera-pair bonus changes the order across cameras but cannot discriminate candidates within one target camera. Temporal scores vary between candidates. The combined variant removed 2,720 implausibly fast candidates and 258 over the generic limit, with no overlap between those rejection sets.

Pair-restricted Rank-1 for timing improved by 38.46 percentage points for 5 to 1 and 6 to 4 (13 eligible queries each). It fell 16.67 points for 3 to 0 and 4 to 0 (18 each). These are small, correlated samples. The per-pair measure includes only queries with positives in that gallery camera. Cases such as long pauses, detours and limited observations can violate the prior. Review each changed result in the viewer before assigning a cause.

## How the graph is built

1. Read only the eight calibration files, ground PLY and [fixed parameters](../../../configs/topology.yaml). Camera centers use -R transpose times T. Optical direction is the third row of R. Use one actual mesh vertex per occupied half-metre XY cell.
2. Project feet and a hypothetical 1.7 m head with the OpenCV lens distortion coefficients. Both must be inside the image, in front of the lens, within the radial validity limit and at least 64 pixels apart vertically. This approximates usable body coverage. It does not model obstacles, occlusion, exact paths or body width.
3. Retain supported camera pairs in both directions. The 56 directed edges have symmetric geometry. There are 13 adjacent and five overlapping unordered pairs. Adjacency uses at least 12 shared cells or a sampled gap at most 12 m. Fewer than 40 sampled cells on either side disables that edge. Missing edges preserve appearance.
4. For each unordered pair draw 4,096 independent endpoint pairs with fixed seed and equal probability of speeds 0.8, 1.4 and 2 m/s. Store travel-time percentiles 5, 50 and 95 using straight-line distance. These are geometric assumptions. No identity labels or trajectories enter graph construction.

## Scoring and safeguards

Use the supplied synchronized capture times mapped through calibration view IDs. An interval covers the first to last selected crop. Order the views by midpoint to choose a direction. Missing or invalid timestamps preserve the appearance rank. The generic filter rejects gaps above 120 s plus one second tolerance.

Timing assigns full compatibility to overlapping coverage with overlapping intervals within tolerance. Otherwise reject midpoint differences plus one second below the minimum sampled gap adjusted by 3 m and divided by 4 m/s. For remaining candidates use a two-sided Gaussian-shaped score around the simulated median, with the appropriate tail width divided by 1.645, a one-second minimum width and one-second tolerance. This is a heuristic compatibility score, not a calibrated probability.

Map cosine to [0,1]. Enabled adjacency and timing terms receive 0.02 and 0.09 respectively. Appearance retains the remaining weight. All settings were fixed before scoring. Rejected positives count against recall and average precision. Empty results count as misses. The observed transition table is calculated only after scoring, from consecutive sampled spans separated by more than one second. It reports 16 supported directions. Unobserved directions remain unknown. Observed counts and time quantiles never set the graph weights.

## Reproduce locally

Use the [Phase 3 inputs](appearance_baseline.md), the SSD and the locked Python 3.11 application environment. No GPU or training service is needed.

```powershell
$py = ".venv-main/Scripts/python.exe"
uv pip install --python $py -r requirements-main.lock
$env:OPENBLAS_NUM_THREADS = "1"
& $py -m scripts.evaluation.topology G:/SCOUT_DATASET/scout
& $py -m scripts.evaluation.view_topology
& $py -m pytest tests/unit -q
```

Open artifacts/scout/topology/index.html beside the generated files and sibling pilot_crops folder. Keep this report private. Select a camera pair on the matrix, change the method and inspect corrected and regressed queries. The footprints show estimated coverage. Lines indicate graph relationships rather than measured walking paths.

- graph.json stores the NetworkX graph, geometry hashes, settings and synthetic time priors.
- footprints.json stores projected ground samples in world XY coordinates.
- decisions.jsonl.gz stores every directed candidate with five decisions, component scores, selected direction and rejection or fallback reasons.
- report.json stores model provenance, input hashes, query rankings, per-pair metrics and retrospective diagnostics.

The graph digest is 1265b3623d94880eb2a42eb36e406aa428ab5703bee5e16c3bf6cad49fe73cba. Two runs matched on graph, outputs and all variant results. All 30,398 decision records passed range and rejection checks.

These findings are validation-only. The reference groups and times derive from sampled annotations. Re-evaluate using automatically detected tracks in Phase 5 and identity assignments in Phase 6. No reserved test or faculty crops were scored.
