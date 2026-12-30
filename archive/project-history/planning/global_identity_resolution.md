# Phase 6 · Anonymous global identity resolution

**Engineering gate passed. Automatic identity accuracy remains below the project targets.** The resolver assigned every track once, reproduced every partition after shuffling, and retained full decision evidence. On SCOUT validation, timing alone produced the highest assignment F1 of the five variants at 15.16%. The combined method reached 15.04%. Keep the combined journeys as an inspectable baseline for Phase 7. Do not treat the generated identities as verified people.

## 6.1 and 6.2 · Inputs and scoring

The worker verifies the [Phase 5.2 run](full_tracking_validation.md) and reads its tracks, selected observations and descriptors with the Phase 4 geometry graph. No annotations enter the automatic matcher. The annotated evaluation uses the original 187 grouped validation views. Its grouping and timing use annotations, and association receives opaque keys. Both experiments are validation-only. The test and faculty partitions remain reserved. There was no fine-tuning.

The worker enumerated 736,552 unordered cross-camera pairs among 1,308 represented tracks. Each pair has one cosine calculation and one score for each Phase 4 variant. The compressed decision archive records track keys, graph ID, cosine, direction by interval midpoint, gap, timing and adjacency evidence. Each variants entry stores score, scoring reason and decision in that order. The combined components record may have null fields after an early filter. The graph file hash is in association.json.

The combined scorer reported 612,940 travel priors, 20,418 shared visibility cases, 56,418 generic window rejections and 46,776 physically too-fast transitions. Neither missing times nor unknown routes occurred. Missing times block merging. Unknown routes fall back to appearance evidence. These cases have synthetic tests.

## 6.3 · Assignment

Engineering defaults are a 0.85 score floor and 0.01 minimum lead over the runner-up. They were fixed across variants without a threshold sweep. Cosine maps to (1 + cosine) / 2 before topology adjustments. The resolver accepts only reciprocal best choices per target camera. This imposes one-to-one direct matches within a camera pair and permits multiple other cameras. It does not force fallback matches when the best choice fails.

Candidates are processed in descending score with canonical key order breaking ordering ties. Every merge checks all pairs across both existing groups. Reject simultaneous same-camera intervals, non-overlapping camera views with simultaneous spans longer than the clock tolerance, missing times and variant-filtered cross-camera pairs. Valid overlap and disjoint same-camera revisits via other cameras are permitted. All five variants share these safety checks, including the appearance baseline. The algorithm is greedy. It can miss fragmented visits and ambiguous alternatives.

Combined decisions included 176 accepted links, 18 component conflicts, 23 redundant edges, 247,051 ambiguous pairs, 11,501 non-mutual choices, 374,589 scores below the floor and 103,194 filtered pairs. The 1,939 automatic tracks formed 1,763 anonymous groups with 118 linked journeys and 1,645 singletons. All 631 tracks lacking descriptors remained separate. IDs are local to the run and variant. Use the association output ID and variant as part of any future persistence key.

## 6.4 · Local review

From the repository root open the private viewer with this command.

```powershell
Start-Process .\artifacts\phase6\review.html
```

Select All before searching for a track. Each journey includes time-ordered segments and representative crops, the accepted links, and up to three alternatives per track. Confidence is the weakest accepted edge score. It is uncalibrated and can be high for a false link. The complete alternatives are in decisions.jsonl.gz. Keep all imagery and generated artifacts local.

- Search for phase51_full-g001018. The travel prior supported a wrong link between c4-t850 and c6-t708 at 0.947. Each had at least 185 matched observations.
- Search for c6-t640 and c7-t874. This missed link had at least 953 matched observations on each side. Shared visibility scored 0.934 but c6-t708 scored 0.937 against c7-t874. The margin rule kept the ambiguous tracks separate.

## 6.5 · Verification

The CLI repeated both automatic and annotated matching after a seeded shuffle and compared sorted sets of track keys independently of identity names. The audit reconstructed all five automatic partitions from the accepted forests, checked candidate coverage and conflicts, then checked journey membership, evidence and crop order against the source files. The browser smoke check exercised next, crop loading, alternative navigation, missing descriptors and empty search. The unit suite passed 39 tests. Both optional skips ran in their dedicated environments with six worker tests and three tracking metric tests passing.

## 6.6 · Validation results

All score columns are percentages. P, R and F1 refer to cross-camera observation pairs. Assignment is end-to-end identity F1. Merges and splits are counts. Each report includes expected, proposed and correct pair counts for all 28 camera pairs.

### Automatic tracks

| Variant | P | R | F1 | Assignment | Purity | Completeness | Consistency | Merges | Splits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Appearance | 79.40 | 1.02 | 2.02 | 14.68 | 71.38 | 11.03 | 46.67 | 276 | 90 |
| Generic | 79.47 | 1.03 | 2.04 | 14.73 | 71.38 | 11.07 | 48.00 | 275 | 90 |
| Adjacency | 79.97 | 0.98 | 1.93 | 14.61 | 71.38 | 10.98 | 46.67 | 275 | 90 |
| Timing | 72.58 | 1.14 | 2.25 | 15.16 | 70.27 | 11.43 | 34.40 | 277 | 90 |
| Combined | 72.74 | 1.13 | 2.22 | 15.04 | 70.27 | 11.33 | 33.90 | 277 | 91 |

### Annotated views

| Variant | P | R | F1 | Assignment | Purity | Completeness | Consistency | Merges | Splits |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Appearance | 95.86 | 35.37 | 51.67 | 57.22 | 98.93 | 57.22 | 94.12 | 2 | 35 |
| Generic | 95.86 | 35.37 | 51.67 | 57.22 | 98.93 | 57.22 | 94.12 | 2 | 35 |
| Adjacency | 95.54 | 32.75 | 48.78 | 55.08 | 98.93 | 55.08 | 93.94 | 2 | 35 |
| Timing | 85.82 | 52.84 | 65.41 | 70.05 | 95.19 | 70.05 | 85.71 | 5 | 28 |
| Combined | 85.45 | 51.31 | 64.12 | 69.52 | 95.19 | 69.52 | 85.71 | 5 | 29 |

### Denominators and failure analysis

For automatic tracks, match boxes independently per camera and frame at IoU >= 0.5. Maximize match count then total IoU. This differs from CLEAR continuity matching. Of 161,273 predicted boxes and 381,238 references, 122,248 were matched. Across local tracks, 868 had no matched reference and 276 matched multiple people. A mixed track can already cause a merge before cross-camera linking. Retain all matched evidence without assigning a majority label to an entire track.

Pair precision counts correct same-person cross-camera box pairs divided by proposed pairs. Recall divides by reference pairs. Unmatched predictions can add false pairs and missed references reduce recall. Long tracks have more weight. Annotated views each contribute one observation. The two experiments have different units and denominators.

Assignment F1 is twice the optimal one-to-one mapped match count divided by predicted plus reference observations. The combined mapping recovered 40,802 boxes. Purity sums dominant reference counts per group over all predictions. Completeness sums the best group count per multi-camera person over all their reference observations. Consistency counts linked groups with one matched person and evidence on every participating camera. False merges count groups containing multiple references and splits count references spanning multiple groups. Undefined ratios are null.

Compared with appearance, timing corrected 59 track pairs and regressed 26 with 141 uncertain. Combined corrected 59 and regressed 28 with 138 uncertain. These diagnostics require exactly one matched person on each side. They include indirect links and weight each track pair equally. Camera pair 1–2 had the highest combined automatic pair F1 at 16.30% across 7,199,636 reference pairs. Investigate local fragmentation, missed detections and descriptor exclusions before attributing low recall to appearance alone. The scripted faculty evaluation is still pending.

## 6.7 · Reproduction

Use the locked main environment, verified Phase 5.2 folder, Phase 3 validation cache, Phase 4 graph and mounted SSD. Choose fresh output paths. The association itself does not require the SSD. Run commands from the repository root.

```powershell
$py = '.venv-main/Scripts/python.exe'
$root = 'G:/SCOUT_DATASET/scout'
$out = 'artifacts/phase6_repeat'
& $py -m scripts.processing.associate --output $out --replay
& $py -m scripts.processing.verify_association $out
& $py -m scripts.evaluation.view_journeys $out
& $py -m scripts.evaluation.evaluate_identity --mode automatic --association $out --root $root --output "$out/automatic"
& $py -m scripts.evaluation.evaluate_identity --mode annotated --association $out --root $root --output "$out/annotated"
& $py -m pytest tests/unit/test_topology_replay.py -q
```

The original output is artifacts/phase6. Load memberships.json and journeys.jsonl only after association.json and verification.json are present. Evaluator reports are in automatic/report.json and annotated/report.json. The review and changes sections are evaluation diagnostics and must stay outside the matching and faculty application inputs.
