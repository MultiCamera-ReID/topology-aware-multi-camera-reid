# Phase 0 · SCOUT foundation and evaluation protocol

Recorded 2026-12-21 on main, starting revision fbb4652 plus working tree changes. Follow [plan 08](08_scout_clipreid.md). Phase 1 can begin without a GPU. Hardware acceptance remains open until the college preflight passes.

## Local development · Windows PowerShell

Use Python 3.11, uv and Docker Desktop. Run from the repository root. Keep existing .env values private. For a new installation set a unique local database password before starting Compose. Use this port override in every native backend or migration terminal. The project name selects a separate volume from older work.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Set POSTGRES_PASSWORD in .env before first startup.
uv venv --python 3.11 .venv-main
$py = ".venv-main/Scripts/python.exe"
uv pip install --python $py -r requirements-main.lock
uv pip check --python $py
& $py scripts/setup/check_environment.py
& $py -m pytest tests/unit -q
$env:POSTGRES_PORT = "55432"
docker compose -p scout-main up -d --wait postgres
& $py -m alembic upgrade head
& $py -m alembic current
$env:RUN_DB_INTEGRATION = "1"
& $py -m pytest -q
& $py -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Skip environment creation on subsequent runs. In another terminal run the following and click **Check backend health** at http://127.0.0.1:8501.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
.venv-main/Scripts/python.exe -m streamlit run app/ui/streamlit_app.py --server.address 127.0.0.1
```

Stop servers with Ctrl+C. Stop the database without removing data using the same port override and `docker compose -p scout-main stop postgres`.

**Local evidence** — Python 3.11.5, 67 compatible packages, environment checker ready. PostgreSQL 16 with pgvector healthy, migration 0001_foundation_baseline at head. Three tests passed including vector cosine distance. Uvicorn and Streamlit started on temporary ports 18000 and 18501. Streamlit AppTest clicked the button and received HTTP 200 with status ok and service backend on retry with a 45-second allowance. The laptop has Intel Iris Xe and no local CUDA. The new environment excludes ML dependencies. Earlier .venv remains untouched.

## College NVIDIA host · Linux or WSL2 x86-64

Use an authorized account and Python 3.11. The training lock was resolved for Linux with PyTorch 2.5.1, torchvision 0.20.1 and CUDA 12.4 runtime packages. Verify host compatibility on-site. This is the Phase 0 training base. Test the pinned upstream adapter and finalize its dependencies during Phase 2.

```bash
nvidia-smi
python3.11 -m venv .venv-training
source .venv-training/bin/activate
python -m pip install -r requirements-training.lock
python -m pip check
mkdir -p artifacts/checkpoints
df -h artifacts/checkpoints
python scripts/setup/check_training.py
```

Record GPU model, driver, free storage, available VRAM and CUDA backward pass result here. Require a successful gradient check before training. Start with a small batch. Estimate peak memory and space for crops, caches and two checkpoints from the pilot before scaling. Keep checkpoints in private persistent storage under artifacts/checkpoints or MODEL_ROOT. Verify a restart can read them. Do not assume shared lab scratch storage persists.

## Data boundaries

The owner confirmed academic use and closed faculty demonstration only. Keep [SCOUT](https://scout.epfl.ch/) media on the external SSD and set SCOUT_ROOT in local .env when mounted. Inspect the available archive layout before extraction. The laptop has about 19 GiB free on D and 152 GiB on C at setup. Avoid full local extraction. Use approved private storage for crops, labels, vectors, checkpoints and logs. Restrict access to project participants and show footage only in closed sessions. No public media, gallery exports or weight redistribution. Remove temporary lab copies after use and delete derivatives after assessment subject to any earlier license or institutional deadline. Record deletion. Check the exact dataset release terms and pretrained weight terms before use. The upstream code license alone does not establish weight permissions.

## Module contracts

All records carry run_id and schema_version. Scope camera IDs by dataset and sequence. Use zero-based decoded frames, integer microseconds relative to a shared sequence origin and half-open pixel boxes [left, top, right, bottom). Preserve original source indices and timestamp provenance. Validate these conversions against overlays in Phase 1.

| Module | Input | Output and validation |
|---|---|---|
| Registration | Source URI, checksum, camera, offset, configuration | Run manifest with UUID, revision, seed, input and model hashes, status and failure reason |
| Ingestion | Registered video | Frame key (video, index), camera, time, dimensions and image. Flag discontinuities |
| Detection | Frame | Person box and confidence in [0,1]. Clip bounds and reject empty boxes |
| Tracking | Ordered frames and detections | Local tracklet scoped by video and camera with ordered boxes and interval. Advance on empty frames |
| Selection | Tracklet and frame references | Observation ID, crop reference, quality and source box. Record exclusion reasons |
| Encoder | Valid crops | Finite unit vector, dimension, checkpoint and transform hashes. Reject incompatible vectors |
| Retrieval | Tracklet descriptor and eligible gallery | Ranked cross-camera candidates with cosine score. Empty results are valid |
| Association | Candidate pair, time gap, graph version | Appearance, time and topology scores, final decision, threshold and reasons. Fall back on unsupported routes |
| Identity | Resolved links | One anonymous membership per tracklet and ordered history. Keep unmatched singletons |
| Evaluation | Frozen predictions and separate labels | Versioned metrics, denominators, exclusions and failure cases |

FastAPI owns database writes. Retry with stable run and item keys. Reject invalid payloads, report conflicts on incompatible retries, and mark incomplete runs failed. Exclude failed runs from evaluation. Never pass ground-truth person IDs into video inference.

## Evaluation draft for Phase 1 sign-off

- Freeze disjoint identities and continuous clips with verified labels. Learn prompts, encoder and graph from training only. Tune all thresholds on validation. Reserve faculty examples separately. Seal test until Phase 9.
- Primary endpoint is micro F1 over unordered eligible cross-camera tracklet pairs. A predicted positive shares an assigned ID. A true positive also shares a verified person. Count false merges as FP and missed links as FN. F1 = 2TP / (2TP + FP + FN). Report undefined denominators explicitly. For predicted tracks freeze overlap matching and unmatched penalties before testing.
- Compare E5 with E2 on identical annotated inputs and both E6 variants on identical predicted tracks. Hold candidate pool, budget and splits fixed. Report paired differences, per-camera support and uncertainty by resampling independent sequences or identities when supported. Avoid significance claims with insufficient independent data.
- Provisional engineering targets inherited from plan 05 are association F1 at least 0.75, precision 0.80 and recall 0.70. Proposed maximum absolute recall loss versus appearance is 0.02. Claim a benefit only with supported positive F1 change within that limit. Report negative results.
- A successful scripted query receives an ID, retrieves all expected cross-camera observations, contains no wrong person and preserves time and camera order. Proposed success is at least 80% overall and 60% per supported camera pair.
- Measure Rank-1/5/10, mAP, detection AP50, tracking HOTA/IDF1, switches, purity, fragmentation, runtime, memory and candidate reduction. Proposed pilot budget is at most 90% of measured GPU memory and sufficient disk to retain two recoverable checkpoints plus 20% free space. Measure throughput before committing to a training duration.
- Record final targets, minimum support, resource limits, reviewer and date after the coverage audit and before training. No target is a measured result.
