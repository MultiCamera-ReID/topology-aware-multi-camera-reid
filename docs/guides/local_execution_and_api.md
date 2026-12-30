# Phase 7 local execution and API

Run commands in PowerShell from the repository root. This service is for a trusted single-machine academic setup. It has no user authentication. Keep the ports on loopback. Never publish images, local identifiers, descriptors, database dumps or environment files. The native worker and API share the repository artifact tree. PostgreSQL writes go through FastAPI.

## Start the stack

On the current laptop the private environment is artifacts/phase7.env. The Compose project scout7 uses PostgreSQL on 55437, FastAPI on 8077 and Streamlit on 8577. These are separate from the existing scout-main project. Reuse the file and project name to retain data.

```powershell
docker compose --env-file artifacts/phase7.env -p scout7 up -d --build --wait
$env:API_BASE_URL = 'http://127.0.0.1:8077'
$env:SCOUT_ROOT = 'G:/SCOUT_DATASET/scout'
$py = '.venv-main/Scripts/python.exe'
Invoke-RestMethod "$env:API_BASE_URL/v1/ready"
```

On a fresh checkout copy .env.example to .env, set a private PostgreSQL password, select available ports and use that file for Compose. Match API_BASE_URL to the host API port. The containers use their own internal addresses. The backend applies Alembic before serving. The CPU worker remains native. For native API development, start only the postgres service, set the matching environment, then run the following in separate terminals. Use available ports if the Compose API or UI is running.

```powershell
.venv-main/Scripts/python.exe -m alembic upgrade head
.venv-main/Scripts/python.exe -m uvicorn app.api.main:app --host 127.0.0.1 --port 8077
# UI terminal
$env:API_BASE_URL = 'http://127.0.0.1:8077'
.venv-main/Scripts/python.exe -m streamlit run app/ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8577
```

Open /docs on the API for interactive OpenAPI and use the Streamlit port to browse results. For native installation use the [Phase 5 environments](automatic_camera_processing.md) including the model files and frozen reference checkout. Install requirements-main.lock with uv. The PyArrow 19 pin is important with NumPy 1.26.

## Run a job

Each command registers the request, claims the run, processes or verifies artifacts and commits through the API. The SCOUT example uses cameras 1 and 2 and frames 8400 through 8419. It requires the SSD and artifacts/scout/topology/graph.json from Phase 4. Video mode expects the named files under DATA_ROOT/videos, typically data/videos. Supply offsets in microseconds on a shared timeline. It uses an uncalibrated graph with no SCOUT routes and has no ground-truth scores. Saved mode reuses the audited Phase 6 baseline and its automatic evaluation.

```powershell
& $py -m scripts.processing.job --request configs/jobs/scout.json --key two-camera-interruption
& $py -m scripts.processing.job --request configs/jobs/video.json --key local-video-v1
& $py -m scripts.processing.job --request configs/jobs/saved.json --key saved-v1
```

The first and third keys already exist in the laptop database. Use a new key for a new execution. A repeated key with identical inputs retrieves or resumes the same run. Different inputs with the same key give HTTP 409. Start is inclusive and end is exclusive. SCOUT is restricted to sequence 1, cameras 0 through 7, and [7800,9600).

For separate registration and later execution use the following flow.

```powershell
$api = "$env:API_BASE_URL/v1"
$job = Invoke-RestMethod "$api/runs" -Method Post -ContentType application/json -Headers @{'Idempotency-Key'='scout-demo-02'} -Body (Get-Content configs/jobs/scout.json -Raw)
& $py -m scripts.processing.job --resume $job.id
$run = "$api/runs/$($job.id)"
$status = Invoke-RestMethod $run
$tracks = Invoke-RestMethod "$run/tracks?limit=50"
$track = $tracks | Where-Object { -not $_.exclusion } | Select-Object -First 1
if ($track) {
    $query = @{track=$track.key;model_id=$status.model_id;limit=5} | ConvertTo-Json
    Invoke-RestMethod "$run/search" -Method Post -ContentType application/json -Body $query
    Invoke-RestMethod "$run/identities/$($track.identity)"
}
Invoke-RestMethod "$run/topology"
Invoke-RestMethod "$run/evaluation"
```

### HTTP contracts

| Endpoint | Request and behavior |
|---|---|
| GET /health and /v1/ready | Process health and database schema availability |
| POST /v1/runs | Idempotency-Key header and one registration JSON from configs/jobs. Returns the run UUID and initial state |
| GET /v1/runs and /v1/runs/{id} | Paginated list and single status with checkpoint attempt numbers |
| POST /v1/runs/{id}/claim | Body with a fresh token UUID. Active claims exclude other workers |
| POST /v1/runs/{id}/progress | Same token with an optional stage or error. Token alone renews the lease |
| POST /v1/runs/{id}/ingest | Same token after all checkpoints. The server resolves trusted local artifact paths. A completed retry returns existing status |
| GET /v1/runs/{id}/tracks | Optional camera filter. Each item has key, identity, camera, time bounds and exclusion |
| GET /v1/runs/{id}/observations and /decisions | Required track query parameter. Ordered frames or canonical pair records |
| POST /v1/runs/{id}/search | Supply model_id and exactly one track or finite 1280-element nonzero vector. Optional exclude array and limit. Track search automatically excludes its source camera |
| GET /v1/runs/{id}/identities/{identity} | Ordered timeline, selected crops, accepted links and alternatives |
| GET /v1/runs/{id}/crops/{track}/{frame} | Selected PNG from the original private run |
| GET /v1/runs/{id}/topology and /evaluation | Versioned graph and stored summaries for this run |

List requests accept limit 1–100 and offset starting at zero. Search returns cosine-ranked hits with a deterministic track-key tie break. An empty gallery returns an empty list. HTTP 404 covers missing runs, identities, crops and descriptors. HTTP 409 covers conflicting keys, wrong models, incomplete jobs or invalid leases. HTTP 422 covers invalid input and failed artifact validation. The client retries connection failures and gateway errors at most twice. Ingestion has a 30-minute timeout.

### Recovery

Jobs move from pending to running, then completed or failed. Registration does not spawn an unattended worker. Start the native CLI to claim a pending job. A five-minute lease is renewed every 30 seconds while a subprocess runs. After a hard crash wait for expiry, then resume the UUID. Each attempt uses artifacts/jobs/{UUID}/{attempt}. Check worker.log there. Tracking, association and evaluation are the three recovery boundaries. An interrupted stage restarts in a fresh attempt directory. Earlier successful checkpoints are retained. Ingestion validation failure rolls back all result writes and clears checkpoints. Correct the problem before retrying. Use a new key if previously completed artifacts or source files have been changed or removed.

### Private backup and restore

Keep both database and artifact backups. Crop files are referenced on disk. Use a new destination database and keep the original intact. The following example uses the laptop container and a new restore name.

```powershell
docker exec personreid-legacy-reidentification-postgres-1 pg_dump -U scout7 -Fc -d scout7 -f /tmp/snapshot.dump
docker cp personreid-legacy-reidentification-postgres-1:/tmp/snapshot.dump artifacts/snapshot.dump
docker exec personreid-legacy-reidentification-postgres-1 createdb -U scout7 scout7_recovery
docker exec personreid-legacy-reidentification-postgres-1 pg_restore --exit-on-error -U scout7 -d scout7_recovery /tmp/snapshot.dump
```

To stop the stack without deleting data use `docker compose --env-file artifacts/phase7.env -p scout7 stop`.
