# Development Setup and First Run

This document is the clean-machine setup runbook for the current repository state. It is written for the system where the project will actually be installed, tested, and developed.

## 1. Current repository status

The repository currently contains the development foundation:

- Python configuration and package boundaries;
- FastAPI backend with `GET /health`;
- SQLAlchemy session/metadata boundary;
- Alembic configuration and an empty foundation migration;
- PostgreSQL with pgvector through Docker Compose;
- Streamlit foundation UI that checks backend health;
- environment, test, Black, and Ruff entry points;
- configuration templates and data/model/artifact policies.

The computer-vision pipeline is not implemented yet. The repository does not currently provide YOLO inference, ByteTrack tracking, OSNet embedding generation, domain database tables, vector ingestion endpoints, cross-camera association, global identity assignment, or a functional search UI.

The setup and acceptance commands below have been prepared from the repository configuration but were not executed in the authoring environment. Run them on the target development system and record any fixes in the team workflow.

## 2. Target machine prerequisites

Install the following before cloning or running the project:

- Git;
- Python 3.11.x;
- Docker Desktop with Docker Compose v2;
- at least one terminal that can run the commands below;
- enough disk space for Python dependencies, Docker images, datasets, and model weights;
- NVIDIA drivers and a compatible PyTorch installation only if GPU-based ML development is required later.

Python 3.11 is the project runtime contract. Python 3.12 or 3.14 may work for isolated experiments, but they are not the supported foundation target.

Verify the tools:

```powershell
git --version
py -3.11 --version
docker --version
docker compose version
```

On Linux or WSL, use `python3.11 --version` instead of `py -3.11 --version`.

## 3. Clone the repository

Clone the repository into a path without unusual permissions or path-length restrictions:

```powershell
git clone <REPOSITORY_URL>
Set-Location .\topology-aware-multi-camera-reid
git status
```

Do not copy private videos, credentials, model weights, or generated output into the repository before reviewing the data policies in [data/README.md](../../data/README.md), [models/README.md](../../models/README.md), and [artifacts/README.md](../../artifacts/README.md).

## 4. Create the Python environment

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

If PowerShell blocks activation, either enable the user-level script policy according to your organization rules or invoke the environment directly:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

### Linux or WSL

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
```

The runtime requirements include FastAPI, Uvicorn, PyYAML, SQLAlchemy, Alembic, psycopg, pgvector, OpenCV, NumPy, PyTorch, Ultralytics, torchreid, and Streamlit. Installation can be slow and may require a compatible Python wheel for the target platform.

## 5. Create local configuration

Copy the tracked template. Never commit the resulting `.env` file:

```powershell
Copy-Item .env.example .env
```

Linux or WSL:

```bash
cp .env.example .env
```

Set a local development password in `.env`. For example:

```dotenv
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=reid_db
POSTGRES_USER=reid_user
POSTGRES_PASSWORD=replace_with_a_local_password
API_HOST=127.0.0.1
API_PORT=8000
STREAMLIT_PORT=8501
API_BASE_URL=http://127.0.0.1:8000
DATA_ROOT=./data
MODEL_ROOT=./models
CONFIG_ROOT=./configs
```

The current configuration loader reads `.env`, then loads these non-secret YAML files:

- `configs/app.yaml`;
- `configs/cameras.yaml`;
- `configs/models.yaml`.

The environment variables override the database connection values and local roots. `configs/database.yaml.example` documents the database shape but is not used as a secret store.

## 6. Prepare local data and model roots

The current foundation does not require a dataset or model weights to start the backend. When ML implementation begins, keep local inputs outside Git and use the configured roots.

Recommended local layout:

```text
data/
├── raw/          original videos
├── processed/    derived frames and metadata
├── crops/        representative person crops
└── annotations/  labels and split manifests

models/
└── <external model weights and metadata>
```

Do not add raw videos, participant data, embeddings, `.pt`, `.pth`, `.bin`, or `.safetensors` files to Git. The current model configuration contains identifiers and placeholders only; it does not download weights.

## 7. Run the environment report

From the repository root, with the virtual environment active:

```powershell
python scripts/setup/check_environment.py
```

The command reports Python version, required package availability, required template files, and Docker availability. It returns exit code `0` only when all checks pass. A `MISSING` result is actionable: install the indicated dependency, correct the interpreter, or install/start Docker.

## 8. Validate code quality and tests

Run the foundation checks before starting services:

```powershell
pytest
ruff check app scripts tests
black --check app scripts tests
python -m compileall -q app scripts tests alembic
git diff --check
```

The unit health test checks the backend health contract. The database test is marked `integration` and is skipped unless `RUN_DB_INTEGRATION=1` is set. These tests do not validate the future detector, tracker, Re-ID, association, or identity pipeline.

To run the database integration test later, first start PostgreSQL and set:

```powershell
$env:RUN_DB_INTEGRATION = "1"
pytest -m integration
```

## 9. Validate and start Docker Compose

Docker Compose reads `.env` automatically when the command is run from the repository root.

First render the configuration without starting services:

```powershell
docker compose config
```

The stack contains:

- `postgres`: `pgvector/pgvector:pg16`, persistent volume, and readiness health check;
- `backend`: Python 3.11 FastAPI image, connected to the Compose network;
- `ui`: Python 3.11 Streamlit placeholder image, connected to the backend.

Build and start the stack:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs --tail=100 postgres backend ui
```

The backend waits for PostgreSQL health. The UI waits for backend health. No native ML worker is part of this Compose stack; ML development is intentionally native at this stage.

## 10. Verify service health

From the host:

```powershell
Invoke-WebRequest http://127.0.0.1:8000/health
Start-Process http://127.0.0.1:8501
```

The backend response should contain:

```json
{"status":"ok","service":"backend"}
```

The Streamlit page is only a foundation shell. Press **Check backend health** to verify that the UI can reach the backend. Search, identity, video, and result workflows are not implemented yet.

## 11. Apply the foundation migration

The current migration is intentionally empty and establishes the Alembic baseline. It does not create the future V1 domain tables.

With the Docker PostgreSQL service running, run this from the host:

```powershell
alembic upgrade head
```

If the virtual environment executable is not active:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

The host `.env` must point to `POSTGRES_HOST=localhost`. The backend container uses `POSTGRES_HOST=postgres` internally through Compose.

Verify the migration table:

```powershell
docker compose exec postgres psql -U $env:POSTGRES_USER -d $env:POSTGRES_DB -c "SELECT version_num FROM alembic_version;"
```

Verify pgvector:

```powershell
docker compose exec postgres psql -U $env:POSTGRES_USER -d $env:POSTGRES_DB -c "SELECT extname FROM pg_extension WHERE extname = 'vector';"
```

If PowerShell environment variables are not loaded into the current shell, use the actual local database username and database name from `.env` in the command.

## 12. Native backend and UI mode

Docker Compose is the recommended foundation mode. For backend debugging without the backend container, keep PostgreSQL running and use a separate terminal with the virtual environment active:

```powershell
$env:POSTGRES_HOST = "localhost"
$env:API_BASE_URL = "http://127.0.0.1:8000"
uvicorn app.api.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal, start the placeholder UI:

```powershell
$env:API_BASE_URL = "http://127.0.0.1:8000"
streamlit run app/ui/streamlit_app.py --server.port 8501
```

Do not run native and Compose backend/UI services on the same ports at the same time.

## 13. Stop and reset services

Stop containers while preserving the PostgreSQL volume:

```powershell
docker compose down
```

Stop containers and remove the database volume only when a complete local reset is intended:

```powershell
docker compose down -v
```

The second command deletes local database state. Do not use it if the database contains work that must be preserved.

## 14. Troubleshooting

### `py -3.11` cannot be found

Install Python 3.11 and ensure the Python launcher can see it. Confirm with `py -0p` on Windows or `which python3.11` on Linux/WSL.

### Package installation fails

Confirm the active interpreter is Python 3.11, upgrade pip, and retry. Some ML packages depend on platform-specific wheels. Do not silently switch to a different interpreter for the project environment; record any compatibility decision with the team.

### Docker port is already allocated

Change `POSTGRES_PORT`, `API_PORT`, or `STREAMLIT_PORT` in `.env`, then rerun `docker compose config` and `docker compose up --build -d`. The backend and UI container health checks use internal container ports and do not change.

### PostgreSQL is unhealthy

Inspect logs:

```powershell
docker compose logs postgres
docker compose ps
```

Confirm that `.env` contains a non-empty `POSTGRES_PASSWORD`, the port is available, and the Docker volume is not corrupted. A destructive reset is `docker compose down -v`, followed by `docker compose up --build -d`.

### Alembic cannot connect

Confirm PostgreSQL is healthy, the host is `localhost` when Alembic runs on the host, and the database values in `.env` match the Compose service. When Alembic runs inside a future container, the host must be `postgres` instead.

### Backend imports fail

Activate `.venv`, install both requirements files, and run `python scripts/setup/check_environment.py`. The backend does not need model weights or an active database merely to import or answer `/health`.

### Model or data paths are missing

That is expected at the foundation stage. Populate local data and model roots only when the corresponding V1 feature phase begins. Do not place those files in Git.

## 15. First-run acceptance record

On the intended development system, record the date, operating system, Python version, Docker version, and results for:

```text
[ ] git status is clean after setup
[ ] Python 3.11 virtual environment created
[ ] runtime requirements installed
[ ] development requirements installed
[ ] .env created locally and not tracked
[ ] environment checker passes
[ ] pytest passes
[ ] ruff check passes
[ ] black --check passes
[ ] docker compose config passes
[ ] Compose services become healthy
[ ] GET /health returns status ok
[ ] Streamlit reaches backend health
[ ] alembic upgrade head succeeds
[ ] pgvector extension is present
[ ] database volume persists after docker compose down
[ ] no data, weights, secrets, or generated outputs appear in git status
```

Do not mark the foundation acceptance complete until the target system has actually run these checks.

## 16. What happens next

After this foundation acceptance passes, the V1 implementation should proceed through reviewed feature branches in dependency order:

1. Domain contracts and reviewed database schema.
2. Dataset and camera metadata foundation.
3. Deterministic video ingestion.
4. Person detection.
5. Camera-local tracking.
6. Representative observations and crops.
7. OSNet embedding baseline.
8. Vector storage and ingestion API.
9. Explainable cross-camera association.
10. Anonymous global identity and history.

Each phase must add its own tests, configuration, migration, documentation, and acceptance evidence. The current skeleton is ready for that work, but it is not itself a functioning end-to-end Re-ID system.
