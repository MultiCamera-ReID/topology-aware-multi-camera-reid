# Phase 7.1 | CLIP-ReID checkpoint handoff

Member A can develop Phase 8 with the frozen model. Member B can train independently. Keep SCOUT data, weights and outputs private for academic use and closed faculty demonstrations. MiPhi support for the project's custom training scripts and export format remains unconfirmed.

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
