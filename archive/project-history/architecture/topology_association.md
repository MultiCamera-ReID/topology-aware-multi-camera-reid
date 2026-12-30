# M8 topology-aware track association

M8 compares two associations over the same text-retrieved tracklets:

1. **Appearance only** uses the existing frozen 1,280-dimensional CLIP-ReID
   descriptor aggregated from the selected person crops.
2. **Topology aware** applies M4's revision-pinned directed transitions and
   symmetric overlap edges to the same appearance and time evidence.

Unknown routes and incomparable clock revisions leave the appearance score
unchanged for that evidence component. Known travel or overlap evidence can
adjust the score; route uncertainty reduces its weight. Candidate pair output
shows the raw appearance cosine, adjusted score, score change, reason, gap and
whether a timing prior was usable. Scores remain ranking evidence, not identity
probabilities. Group IDs are request-local suggestions and do not create
permanent person identities.

## Processing and cache

The M6 plan now schedules a separately versioned `appearance` stage after
tracking. The worker encodes up to three selected crops per track with the
existing CLIP-ReID visual tower and averages the normalized crop vectors into
one normalized 1,280-dimensional track descriptor. The vector is stored in
`archive_appearance_vectors`; original recordings and frame observations are
unchanged. Its feature fingerprint includes both the appearance model and
tracking pipeline, so it cannot reuse a descriptor for a different track
definition. A semantic cache hit remains reusable.

M8 association reads the topology revision stored on the confirmed search
plan. Publishing a newer site topology does not rewrite old search results.
Effective edge periods are checked against the candidate transition time.
Transition travel priors are used only when both recordings carry the same
clock revision; the current registry has no measured clock-error bound, so
different or missing revisions are treated as incomparable.

## Evaluation

Run the archive comparison against a completed request with the SCOUT sequence
1 MOT annotations:

```powershell
$env:POSTGRES_DB = "m1_m5_preview"
$env:POSTGRES_PORT = "55440"
.venv-main/Scripts/python.exe -m scripts.evaluation.archive_association <request-id> `
  --annotations C:/Users/fayas/SCOUT_local/annotations/mot_format/sequence_1 `
  --output artifacts/evaluations/m8/archive-association.json
```

The report matches processed detections to MOT boxes at IoU 0.50, labels a
tracklet only with at least three matched observations and majority identity
purity of at least 0.50, then reports cross-camera pair precision, recall and
F1 for appearance-only and topology-aware groups using identical tracklets.
The first 60-second, 8-camera run produced 333 tracklets; 148 met the labeling
rule, with mean identity purity 0.923. Appearance only predicted 75 cross-
camera links (11 correct of 209 possible; precision 0.147, recall 0.053, F1
0.077). Topology aware predicted 70 links (16 correct of 209; precision
0.229, recall 0.077, F1 0.115). These are encouraging results for this one
scope, not a held-out or production estimate. The topology came from the
saved SCOUT geometry and was marked medium uncertainty. Repeat on held-out
sequences, with missing footage and clock perturbations, before claiming a
general topology benefit.

## Operator behavior

The `/investigate` result panel shows both group assignments and up to eight
candidate-pair comparisons. The site topology revision and whether any
relationships are configured are explicit. With no configured edges, the
topology-aware groups should match the appearance-only groups. Operators can
configure camera relationships in Camera registry; M8 does not infer routes
from camera numbers or folder paths.

Remaining production work includes calibrated clock uncertainty, larger-scope
candidate generation, identity review persistence and held-out multi-sequence
evaluation. Those require explicit data and are not inferred from this demo.
