# Phase 7.1 | CLIP-ReID checkpoint handoff

Member A can develop Phase 8 with the frozen model. Member B can train independently using the [GPU quick start](clipreid_gpu_walkthrough.md). Keep SCOUT data, weights and outputs private for academic use and closed faculty demonstrations.

## Offline verification for the epoch 5 candidate

Run this from the integration checkout with the CPU worker environment. The command uses the original primary development manifest and validation PNGs in their manifest-relative locations. Keep the pinned CLIP checkout and matching base weights in their standard local directories. Keep the registry, scores, rankings and feature arrays private.

Supply the trusted checkpoint digest from the handoff. The private Phase 1 review identifies the two IDs flagged before replay. Use those same IDs across models. The example assumes the review and checkpoint are staged together.

```powershell
$incoming = 'artifacts/incoming/epoch05'
$review = Get-Content "$incoming/review.json" -Raw | ConvertFrom-Json
$ids = @($review.review_flags.row.pid | Sort-Object -Unique)
if ($ids.Count -ne 2) { throw 'Check the two preselected identities' }
if (!$expectedSha) { throw 'Set the verified checkpoint SHA-256 first' }
.venv-worker/Scripts/python.exe -m scripts.evaluation.replay_epoch5 `
  "$incoming/best_visual.pt" --sha256 $expectedSha --data artifacts/m17a `
  --exclude $ids[0] $ids[1] --output artifacts/replay05-new
```

Choose a fresh output directory on every run. The CPU worker scores frozen weights, loads epoch 5 directly, imports the same checkpoint twice into a private registry under that directory and starts another process for the registry replay. It leaves the installation default unchanged.

The locked analysis must reproduce 76 and 182 first-place hits across 187 queries, and match the original mAP values within 0.00001. Both sensitivity runs remove the flagged identities from queries and gallery. The scorer excludes same-camera candidates and rejects queries without cross-camera positives. Ranking files use zero-based indices into the original sorted query and gallery lists, including for the reduced comparison.

A successful run writes `reload.json` after verifying identical CPU vectors, rankings and scores for the direct and registered candidate. Partial files alone do not establish success. This report documents offline reproduction. Promotion still requires the independent handoff check, archive pilot and release review in the [integration plan](../architecture/CLIPREID_EPOCH5_INTEGRATION_PLAN.md).

## Member B

Return Stage 2 best_visual.pt and reload.json from the same successful run through approved private storage. Confirm the SHA-256 separately. Include the training revision, development.csv digest and validation results. Stage 1 prompts, resume checkpoints and generic CLIP exports are incompatible.

## Member A

Use the repository root, Phase 7 environment and running services. Keep the pinned reference checkout, base weights, original job artifacts and graph available. Connect the SCOUT SSD for evaluation. Place trusted files under artifacts/incoming and check the report digest against Member B's copy.

~~~powershell
$env:API_BASE_URL = 'http://127.0.0.1:8077'
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$api = "$env:API_BASE_URL/v1"
$report = Get-Content artifacts/incoming/reload.json -Raw | ConvertFrom-Json
.venv-worker/Scripts/python.exe -m scripts.processing.import_encoder artifacts/incoming/best_visual.pt --sha256 $report.sha256
Invoke-RestMethod "$api/models"
~~~

The importer checks the digest, model configuration, development manifest, epoch, tensor keys, shapes, types and finite values. It installs an inference archive and metadata under artifacts/encoders. The printed ID selects that version. Frozen remains the default.

## Replay and compare

Start with the local two-camera job. Substitute the printed ID.

~~~powershell
$model = '<encoder ID>'
$parent = '044d3db5-1392-4498-ab77-4e1cb901391f'
.venv-main/Scripts/python.exe -m scripts.processing.job --reencode $parent --model-id $model --key "small-$model"
$run = '<completed child UUID>'
$result = Invoke-RestMethod "$api/runs/$run/comparison"
$result.combined_delta
~~~

Then repeat with parent 55aedbc4-d552-451d-a7e6-c3ab90e323e3 and key "full-$model" for all eight cameras over validation frames 7800 through 9599. These UUIDs belong to this workstation. Elsewhere use the corresponding completed original runs. Resume interrupted jobs with --resume and the child UUID.

Each child retains source track keys under a separate job UUID. Allow space for copies of the selected PNGs and tracking tables. The worker skips detection and tracking, rebuilds descriptors, reruns association and scores SCOUT against annotations. Video runs lack identity labels. Older runs have no historical crop digest, so comparisons verify the copies against current source PNGs. New runs also record the digest at ingestion.

## Phase 8 integration

List GET /v1/models. Fresh scout and video requests accept encoder_id. For replay, POST /v1/runs with the original sources and range, parent_id and encoder_id. Set mode to scout for a saved parent. Launch the native worker with --resume. GET /v1/runs/{child}/comparison provides both sets of metrics and candidate minus original deltas. Review combined F1, assignment F1, precision, recall, false merges, splits and camera-pair regressions before selecting a model. Reserve held-out testing for final evaluation.

The frozen smoke test used cameras 1 and 2 over frames 8400 through 8419. It produced 16 descriptors and unchanged identity scores. A separate temporary checkpoint with a modified projection verified weight loading. Both checks measure integration only.
