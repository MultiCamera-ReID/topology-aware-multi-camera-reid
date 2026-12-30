# 04 — Repository and Environment Setup

**Project:** Topology-Aware Multi-Camera Person Re-Identification  
**Repository:** `topology-aware-multi-camera-reid`  
**Status:** **LOCKED for V1**  
**Purpose:** Define the repository structure, development environment, configuration strategy, Docker setup, dependency management, Git workflow, naming conventions, and local development standards before implementation begins.

---

## 1. Objective

This issue establishes a clean and reproducible software environment for the V1 implementation.

The repository must make it clear:

- where application code belongs,
- where model-specific code belongs,
- where data and annotations belong,
- where experiments and notebooks belong,
- where database and API code belong,
- how developers configure the system,
- how the team runs the project locally,
- how Docker is used,
- how database migrations are managed,
- how branches and pull requests are named,
- and which files must never be committed.

The structure is designed for the current V1 baseline while leaving clear extension points for later V2/V3 capabilities.

---

# 2. Locked V1 Technology Decisions

| Area | V1 Decision |
|---|---|
| Language | Python |
| Python version | **Python 3.11** |
| Environment | **`venv` + `pip`** |
| Dependency files | `requirements.txt` + `requirements-dev.txt` |
| Detector | **Ultralytics YOLOv8** |
| Tracker | **ByteTrack** |
| Re-ID baseline | **OSNet** |
| Later Re-ID model | **CLIP-ReID**, after custom campus data is available |
| API | **FastAPI** |
| ORM / DB access | **SQLAlchemy** |
| DB migrations | **Alembic** |
| Database | **PostgreSQL** |
| Vector storage/search | **pgvector** |
| V1 vector search | **PostgreSQL + pgvector only** |
| UI | **Streamlit** |
| Image/video processing | OpenCV |
| Numerical processing | NumPy |
| Deep learning framework | PyTorch |
| Testing | Pytest |
| Formatting | Black |
| Linting | Ruff |
| Static typing | Practical type hints; mypy not mandatory in V1 |
| Container orchestration | Docker Compose |
| GPU model development | Native local Python environment initially |
| Source control | Git + GitHub |
| Git LFS | **Not used for main project data/model files** |

---

# 3. Locked Repository Structure

```text
topology-aware-multi-camera-reid/
│
├── README.md
├── .gitignore
├── .env.example
├── requirements.txt
├── requirements-dev.txt
├── docker-compose.yml
│
├── docker/
│   ├── backend/
│   │   └── Dockerfile
│   ├── ui/
│   │   └── Dockerfile
│   └── postgres/
│       └── init/
│
├── configs/
│   ├── app.yaml
│   ├── cameras.yaml
│   ├── models.yaml
│   └── database.yaml.example
│
├── docs/
│   ├── planning/
│   ├── architecture/
│   │   └── diagrams/
│   ├── requirements/
│   ├── research/
│   │   ├── literature/
│   │   ├── datasets/
│   │   ├── experiments/
│   │   └── findings/
│   ├── decisions/
│   │   └── ADRs/
│   └── guides/
│
├── app/
│   ├── core/
│   ├── detection/
│   ├── tracking/
│   ├── reid/
│   ├── pipeline/
│   ├── association/
│   ├── identity/
│   ├── storage/
│   ├── api/
│   ├── ui/
│   └── utils/
│
├── scripts/
│   ├── setup/
│   ├── data/
│   ├── processing/
│   └── evaluation/
│
├── notebooks/
│   ├── 01_detection/
│   ├── 02_tracking/
│   ├── 03_reid/
│   ├── 04_association/
│   └── experiments/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
│
├── data/
│   ├── raw/
│   ├── processed/
│   ├── crops/
│   ├── annotations/
│   └── README.md
│
├── models/
│   └── README.md
│
├── alembic/
│   ├── versions/
│   └── env.py
│
└── artifacts/
    └── README.md
```

---

# 4. Root-Level Files

## `README.md`

The main entry point for anyone entering the repository.

It should eventually contain:

- project purpose,
- V1 scope,
- current architecture,
- repository map,
- installation instructions,
- local run instructions,
- Docker instructions,
- dataset setup instructions,
- model setup instructions,
- testing/linting commands,
- contribution workflow,
- links to important documentation.

The README should remain useful even to a teammate who has never worked on the project before.

### Do not put here

Avoid putting long research notes, implementation history, experiment logs, or large architecture details directly in `README.md`. Those belong in `docs/`.

---

## `.gitignore`

The central protection against accidentally committing local/generated/private material.

It must cover at minimum:

```text
# Python
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/
.ruff_cache/
.mypy_cache/

# Environment / secrets
.env

# Jupyter
.ipynb_checkpoints/

# Data
data/raw/
data/processed/
data/crops/
data/videos/
data/generated/

# Model weights
*.pt
*.pth
*.bin
*.safetensors

# Runtime artifacts
artifacts/*
logs/
outputs/
runs/

# Video / large media
*.mp4
*.avi
*.mov
*.mkv
*.webm

# OS / IDE
.DS_Store
Thumbs.db
.vscode/
.idea/
```

The repository should still track lightweight documentation such as:

```text
data/README.md
models/README.md
artifacts/README.md
```

and small test fixtures where appropriate.

---

## `.env.example`

Template for environment variables that a developer must provide locally.

Example:

```env
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=reid_db
POSTGRES_USER=reid_user
POSTGRES_PASSWORD=change_me

API_HOST=127.0.0.1
API_PORT=8000

STREAMLIT_PORT=8501
```

`.env` is local-only and must never be committed.

The `.env.example` file contains placeholders, not real credentials.

---

## `requirements.txt`

Contains runtime dependencies required by the application.

Examples include packages needed for:

- PyTorch,
- Ultralytics,
- tracking,
- OSNet/Re-ID implementation,
- FastAPI,
- SQLAlchemy,
- PostgreSQL/pgvector connectivity,
- Alembic,
- OpenCV,
- NumPy,
- Streamlit,
- configuration handling.

Exact pinned versions should be established during environment setup and tested together.

---

## `requirements-dev.txt`

Contains development-only dependencies such as:

- pytest,
- Black,
- Ruff,
- optional type-checking tools,
- test utilities,
- development helpers.

A developer should be able to reproduce the development environment from the two requirements files.

---

## `docker-compose.yml`

Defines the V1 application services.

The initial Compose stack contains:

```text
postgres
backend
ui
```

The ML/camera workers remain native initially because active GPU model development is expected.

Later, a GPU-enabled worker service can be added without changing the overall architecture.

---

# 5. Docker Directory

```text
docker/
├── backend/
│   └── Dockerfile
├── ui/
│   └── Dockerfile
└── postgres/
    └── init/
```

## `docker/backend/`

Docker configuration for the FastAPI backend.

The backend image should contain:

- Python 3.11,
- runtime application dependencies,
- application source,
- configuration required to start the API.

The backend container must communicate with PostgreSQL through the Compose network.

### It should not

- store persistent database files,
- contain credentials directly in the image,
- contain the project's raw CCTV dataset,
- contain committed model weights.

---

## `docker/ui/`

Docker configuration for the Streamlit UI.

The UI connects to the backend API rather than becoming another independent database client.

This preserves the FastAPI boundary:

```text
Streamlit UI
      │
      ▼
FastAPI
      │
      ▼
SQLAlchemy
      │
      ▼
PostgreSQL + pgvector
```

---

## `docker/postgres/init/`

Optional initialization scripts for PostgreSQL.

This area can contain lightweight database initialization needed to enable or prepare pgvector-related database features.

Application schema evolution should be handled by **Alembic**, not by repeatedly modifying ad-hoc initialization scripts.

---

# 6. Configuration Directory

```text
configs/
├── app.yaml
├── cameras.yaml
├── models.yaml
└── database.yaml.example
```

The configuration rule is:

> **YAML = project configuration. `.env` = secrets and machine/environment-specific values.**

## `configs/app.yaml`

Application-level configuration.

Possible content:

```yaml
project_name: topology-aware-multi-camera-reid
environment: development
log_level: INFO
```

This file should hold non-secret application settings.

## `configs/cameras.yaml`

Defines the configured cameras used by the application.

Possible structure:

```yaml
cameras:
  - camera_id: CAM_01
    name: corridor_1
    source: local_video
    enabled: true

  - camera_id: CAM_02
    name: corridor_2
    source: local_video
    enabled: true
```

Real credentials or private stream URLs should not be committed.

## `configs/models.yaml`

Defines model selection and model-related configuration.

This is particularly important for the planned Re-ID migration.

Example:

```yaml
detector:
  name: yolov8
  task: detect

tracker:
  name: bytetrack

reid:
  name: osnet
  version: v1
```

Later, this can change to:

```yaml
reid:
  name: clip-reid
  version: campus-v1
```

without forcing a redesign of the rest of the system.

The storage model must therefore keep Re-ID embeddings associated with their model/version.

## `configs/database.yaml.example`

Documents the expected non-secret database configuration structure.

Actual credentials should come from `.env`.

---

# 7. Documentation Directory

```text
docs/
├── planning/
├── architecture/
│   └── diagrams/
├── requirements/
├── research/
│   ├── literature/
│   ├── datasets/
│   ├── experiments/
│   └── findings/
├── decisions/
│   └── ADRs/
└── guides/
```

The documentation structure is intentionally separated from source code.

## `archive/project-history/planning/`

Contains planning and scope decisions.

Current planning documents include:

```text
scope_and_definition.md
technology_stack_and_architecture.md
repository_and_environment_setup.md
```

Future planning issues can continue the numbering.

Examples:

```text
05_dataset_strategy.md
06_reid_training_strategy.md
07_evaluation_plan.md
```

## `docs/architecture/`

Contains implementation architecture.

```text
system_architecture.md
data_flow.md
module_interfaces.md
diagrams/
```

### `system_architecture.md`

Describes components and how they interact.

### `data_flow.md`

Describes movement of information such as:

```text
Video
 → Detection
 → Tracking
 → Tracklet
 → Person Observation
 → Re-ID Embedding
 → API ingestion
 → PostgreSQL + pgvector
 → Association
 → Global Identity
 → Search
```

### `module_interfaces.md`

Documents the contracts between modules.

For example:

```text
Detection → Tracking
Tracking → Re-ID
Re-ID → Pipeline
Pipeline → API
API → Storage
Storage → Association
Association → Identity
```

### `diagrams/`

Contains architecture diagrams and exported diagram files that are small enough to track.

## `docs/requirements/`

```text
SRS.md
SDD.md
```

### `SRS.md`

Formal Software Requirements Specification. It defines what the system is required to do.

### `SDD.md`

Formal Software Design Description. It defines how the system is designed to satisfy those requirements.

Planning documents explain project decisions; SRS/SDD define the formal project specification.

## `docs/research/`

```text
literature/
datasets/
experiments/
findings/
```

### `literature/`

Papers, paper summaries, and literature-review notes.

### `datasets/`

Dataset studies and decisions.

Examples:

```text
market1501.md
dukemtmc_reid.md
msmt17.md
campus_dataset_plan.md
```

### `experiments/`

Experiment plans, configurations, and experiment documentation.

Large generated results should not automatically be committed here.

### `findings/`

Conclusions from experiments, validation results, and technical findings that are important enough to preserve.

## `docs/decisions/ADRs/`

ADR means **Architecture Decision Record**.

An ADR should explain a significant technical choice.

Examples:

```text
ADR-001-python-3-11.md
ADR-002-postgresql-pgvector.md
ADR-003-fastapi-data-boundary.md
ADR-004-osnet-v1-reid.md
```

A typical ADR should answer:

```text
Decision
Context
Options considered
Reason for selection
Consequences
```

## `docs/guides/`

```text
development_setup.md
dataset_setup.md
contribution_guide.md
```

These are practical instructions for team members.

---

# 8. Application Source Structure

The V1 source tree is:

```text
app/
├── core/
├── detection/
├── tracking/
├── reid/
├── pipeline/
├── association/
├── identity/
├── storage/
├── api/
├── ui/
└── utils/
```

These are organized by responsibility rather than by individual teammate. No teammate permanently owns an entire architectural layer.

---

## `app/core/`

Shared application foundations.

```text
app/core/
├── config.py
├── logging.py
└── models.py
```

Responsibilities:

- configuration loading/validation,
- shared logging,
- common domain/data models.

`models.py` should not become a dump for every database table; it is for genuinely shared domain representations.

---

## `app/detection/`

Handles person detection using **Ultralytics YOLOv8**.

Typical responsibilities:

- model loading,
- frame inference,
- person-class filtering,
- bounding-box output,
- confidence handling,
- detector-specific preprocessing.

The rest of the application should not depend heavily on Ultralytics-specific internal objects. The module should expose clean project-level detection representations.

---

## `app/tracking/`

Handles **ByteTrack** and camera-local tracking.

Responsibilities:

- association of detections over consecutive frames,
- camera-local track IDs,
- tracklet creation,
- tracklet continuation,
- tracklet termination.

Important distinction:

```text
Local Track ID != Global Person ID
```

A local tracklet only describes a person's trajectory within one camera. Global identity is handled separately.

---

## `app/reid/`

Contains all Re-ID functionality.

V1 uses:

```text
OSNet
```

Later:

```text
CLIP-ReID
```

The interface should be model-agnostic.

Conceptually:

```text
Image crop
    ↓
ReID preprocessing
    ↓
ReID model
    ↓
Embedding vector
```

The module should contain clear boundaries around:

- model loading,
- preprocessing,
- embedding extraction,
- normalization,
- similarity computation.

Avoid spreading OSNet-specific code throughout the entire application. This makes the later CLIP-ReID migration easier.

---

## `app/pipeline/`

Coordinates the processing workflow.

This is where camera-worker/orchestration logic belongs.

Conceptual V1 pipeline:

```text
Camera input
    ↓
Frame handling
    ↓
Detection
    ↓
Tracking
    ↓
Tracklet observations
    ↓
Representative observation/crop
    ↓
Re-ID embedding
    ↓
FastAPI ingestion
```

The pipeline owns orchestration. Individual model implementations remain in their respective modules.

---

## `app/association/`

V1 cross-camera association.

V1 scope is intentionally simple:

```text
appearance / Re-ID based matching
```

The association module decides whether an observation/tracklet can be associated with an existing anonymous global identity using the available appearance information.

Later V2/V3 work may introduce:

- quality,
- pose,
- temporal reasoning,
- motion,
- topology.

Those extensions should be added incrementally rather than pre-creating unused V2/V3 modules.

---

## `app/identity/`

Manages anonymous global identities.

Responsibilities:

- creating global IDs,
- assigning observations to global IDs,
- maintaining basic identity history,
- handling identity references.

Example:

```text
Person_001
Person_002
Person_003
```

The system does not use names or face-recognition identities.

Global identity management is separate from camera-local tracking.

---

## `app/storage/`

The database access layer.

V1 technology:

```text
PostgreSQL
    +
pgvector
    +
SQLAlchemy
    +
Alembic
```

Responsibilities:

- SQLAlchemy ORM/database models,
- repository/data-access logic,
- database session management,
- vector storage/search operations,
- persistence of observations and identity information.

The rest of the application should preferably interact with storage through clear interfaces rather than scattering raw SQL across modules.

---

## `app/api/`

FastAPI application and request/response schemas.

This is the **central data boundary** of V1.

Intended flow:

```text
Camera / ML Worker
        │
        │ HTTP/API
        ▼
     FastAPI
        │
        ▼
   SQLAlchemy
        │
        ▼
PostgreSQL + pgvector
```

Camera workers should **not directly connect to PostgreSQL** during normal operation.

Benefits:

- single ingestion boundary,
- centralized validation,
- easier authentication later,
- easier testing,
- reduced coupling between ML code and the database.

Direct database access is permitted only for controlled internal/admin use when justified.

Possible API areas include:

```text
/health
/observations
/embeddings
/identities
/search
```

Exact endpoints are finalized during API implementation.

---

## `app/ui/`

Streamlit application.

The UI is a client of the backend API.

Conceptually:

```text
Streamlit
    ↓
FastAPI
    ↓
PostgreSQL + pgvector
```

The UI must not duplicate core business logic. For example, global identity association decisions belong in application services, not in Streamlit callbacks.

---

## `app/utils/`

Reusable utilities that do not clearly belong to one domain module.

Examples:

- file/path helpers,
- timestamp utilities,
- image utilities,
- serialization helpers,
- validation helpers.

Do not put domain-specific logic here merely because it is convenient.

Examples:

```text
Re-ID preprocessing → app/reid/
Database helper     → app/storage/
Camera configuration → app/core/config.py
```

---

# 9. Scripts Directory

```text
scripts/
├── setup/
├── data/
├── processing/
└── evaluation/
```

Scripts are command-line utilities and repeatable operational tasks. They should not contain the core application business logic.

## `scripts/setup/`

Environment or local setup helpers.

Examples:

```text
check_environment.py
initialize_local_data.py
```

## `scripts/data/`

Dataset management.

Examples:

```text
prepare_dataset.py
validate_annotations.py
build_metadata.py
```

## `scripts/processing/`

Offline or batch processing.

Examples:

```text
extract_frames.py
generate_crops.py
generate_embeddings.py
```

## `scripts/evaluation/`

Evaluation utilities.

Examples:

```text
evaluate_reid.py
evaluate_association.py
```

Evaluation scripts should produce reproducible measurements rather than manually edited result files.

---

# 10. Notebooks Directory

```text
notebooks/
├── 01_detection/
├── 02_tracking/
├── 03_reid/
├── 04_association/
└── experiments/
```

Notebooks are for:

- demonstrations,
- exploration,
- model validation,
- experiments,
- faculty prototypes,
- visual analysis.

They are not the primary location for reusable production logic.

Whenever notebook code becomes reusable application functionality, move it into `app/` and import it from the notebook.

## `01_detection/`

Detection experiments and demos.

## `02_tracking/`

ByteTrack experiments and local tracklet validation.

## `03_reid/`

OSNet experiments and Re-ID embedding validation. Later this can contain CLIP-ReID experiments.

## `04_association/`

Cross-camera matching experiments.

## `experiments/`

Broader controlled experiments that span multiple modules.

Notebook naming:

```text
01_detection_demo.ipynb
02_yolov8_validation.ipynb
01_osnet_baseline.ipynb
02_osnet_campus_test.ipynb
```

---

# 11. Tests Directory

```text
tests/
├── unit/
├── integration/
└── fixtures/
```

## `tests/unit/`

Tests individual functions/classes in isolation.

Examples:

```text
test_config.py
test_detection_schema.py
test_identity_manager.py
test_similarity.py
```

Unit tests should be fast and avoid requiring the full system.

## `tests/integration/`

Tests interactions between real components.

Examples:

```text
API → storage
storage → PostgreSQL
association → identity
```

Docker services can be used for integration testing when needed.

## `tests/fixtures/`

Small controlled test data such as:

- small images,
- tiny JSON payloads,
- mock metadata,
- synthetic embeddings.

Do not place the real CCTV dataset here.

---

# 12. Data Directory

```text
data/
├── raw/
├── processed/
├── crops/
├── annotations/
└── README.md
```

This directory is for local/project data, but large contents are excluded from Git.

## `data/raw/`

Original source videos and untouched input data.

Raw data should never be modified in place.

## `data/processed/`

Derived data generated from raw inputs.

Examples:

- extracted frames,
- normalized metadata,
- processed clips,
- intermediate datasets.

## `data/crops/`

Person crops produced by the detection/tracking/processing pipeline.

Useful for:

- Re-ID testing,
- training preparation,
- manual inspection,
- annotation.

They remain outside Git.

## `data/annotations/`

Labels and metadata required for supervised development.

Possible contents:

```text
person_identity/
camera_mapping/
tracklet_annotations/
dataset_schema/
```

Lightweight schemas/documentation can be tracked even when actual annotation files are too large or private.

## `data/README.md`

Documents:

- expected dataset structure,
- what each directory means,
- required metadata,
- naming conventions,
- how a new team member obtains data,
- privacy/access requirements.

---

# 13. Models Directory

```text
models/
└── README.md
```

Model weights are deliberately kept outside Git.

Examples of files that must not be committed:

```text
*.pt
*.pth
*.bin
*.safetensors
```

`models/README.md` should explain:

- which models are used,
- where weights come from,
- expected filenames/locations,
- how to download or obtain them,
- expected model/version identifiers.

V1 uses OSNet. The storage design must remain model/version-aware so later CLIP-ReID embeddings can coexist or be introduced without pretending they are identical to OSNet embeddings.

---

# 14. Alembic Directory

```text
alembic/
├── versions/
└── env.py
```

Alembic manages database schema migrations.

Example evolution:

```text
Initial schema
     ↓
Add observations table
     ↓
Add embeddings table/vector column
     ↓
Add observation metadata
     ↓
Add identity history
```

Developers should not manually alter a shared schema and leave the repository without a corresponding migration.

Every schema change intended for the team should be represented by an Alembic migration.

---

# 15. Artifacts Directory

```text
artifacts/
└── README.md
```

For locally generated project outputs that should not normally be committed.

Examples:

- model outputs,
- evaluation reports,
- generated videos,
- visualizations,
- temporary result bundles,
- exported embeddings.

The `README.md` remains tracked so the purpose is documented.

---

# 16. Environment Setup

The canonical local Python environment is:

```text
Python 3.11
      +
venv
      +
pip
```

## Windows PowerShell

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

## Linux / WSL

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

The exact commands should be mirrored in `docs/guides/development_setup.md`.

---

# 17. Dependency Management Rules

The project uses `pip` and requirement files.

Rules:

1. Do not silently install a dependency on only one developer's machine.
2. Any dependency required by source code must be documented in `requirements.txt`.
3. Any development-only dependency must be documented in `requirements-dev.txt`.
4. After dependency changes, the updated requirement files must be committed through a PR.
5. Avoid unnecessary packages; every dependency should have a clear purpose.
6. Model/runtime dependencies that differ between CPU and GPU environments must be documented clearly.

---

# 18. Docker Strategy

Docker is used from the beginning for the shared application infrastructure, but not every component is forced into containers immediately.

## Initial V1 architecture

```text
                ┌───────────────────┐
                │ Streamlit (Docker)│
                └─────────┬─────────┘
                          │
                          ▼
                ┌───────────────────┐
                │ FastAPI (Docker)  │
                └─────────┬─────────┘
                          │
                          ▼
              ┌────────────────────────┐
              │ PostgreSQL + pgvector  │
              │       (Docker)          │
              └────────────────────────┘

       Native Python 3.11 / GPU
                  │
                  ▼
       Camera + ML worker code
      YOLOv8 + ByteTrack + OSNet
```

This separation is intentional. GPU experimentation is easier natively while database/API/UI infrastructure remains reproducible through Docker.

---

# 19. Local Run Modes

Two normal development modes should be supported.

## Mode A — ML Development

Use when actively developing or testing detection, tracking, and Re-ID.

```text
Native Python worker
        +
Docker PostgreSQL
        +
Docker FastAPI
        +
Docker Streamlit
```

The worker communicates with FastAPI over the configured local API endpoint.

## Mode B — Full Application Stack

Later, once the worker is stable enough:

```text
Docker Compose
├── postgres
├── backend
├── ui
└── optional GPU worker
```

The GPU worker is introduced only after model/runtime dependencies are stable enough to justify additional container complexity.

---

# 20. Service Responsibilities

## `postgres`

Responsibilities:

- persistent application database,
- observation storage,
- identity storage,
- vector storage/search through pgvector.

Persistent database storage must use a Docker volume.

## `backend`

Responsibilities:

- FastAPI routes,
- request validation,
- application services,
- SQLAlchemy access,
- storage integration.

## `ui`

Responsibilities:

- Streamlit pages,
- user interaction,
- search interface,
- result visualization.

## ML Worker

Initially native.

Responsibilities:

- camera input,
- YOLOv8 detection,
- ByteTrack tracking,
- OSNet embedding generation,
- sending observations to FastAPI.

---

# 21. API/Data Boundary

This is a major architectural rule for V1:

> **Camera/ML workers do not directly access PostgreSQL.**

Instead:

```text
ML Worker
   │
   │ HTTP/API
   ▼
FastAPI
   │
   ▼
SQLAlchemy
   │
   ▼
PostgreSQL + pgvector
```

Benefits:

- fewer database dependencies in ML code,
- centralized input validation,
- consistent authentication boundary later,
- simpler testing,
- cleaner separation between inference and persistence,
- easier evolution toward multiple workers.

Direct database access is limited to controlled internal/admin use when justified.

---

# 22. Database and Migration Rules

V1 database access:

```text
Application
   ↓
SQLAlchemy
   ↓
PostgreSQL
```

Vector search:

```text
Embedding
   ↓
pgvector
   ↓
PostgreSQL similarity search
```

V1 does **not** add FAISS.

Alternative vector-search technologies should only be reconsidered after V1 exists and real evidence shows PostgreSQL + pgvector is insufficient.

Database schema changes must use Alembic.

Typical workflow:

```bash
alembic revision --autogenerate -m "add observations table"
alembic upgrade head
```

Generated migrations must be reviewed before being committed.

---

# 23. Re-ID Model Migration Rule

V1 Re-ID implementation:

```text
OSNet
```

Planned later model:

```text
CLIP-ReID
```

The repository must avoid coupling the system to one embedding implementation.

A stored embedding should conceptually contain metadata such as:

```text
embedding_id
observation_id
model_name
model_version
embedding_dimension
vector
created_at
```

Examples:

```text
OSNet / v1
```

Later:

```text
CLIP-ReID / campus-v1
```

The system should not overwrite old OSNet embeddings merely because CLIP-ReID becomes the new primary model. This enables controlled comparison and migration.

---

# 24. Model and Large-File Policy

GitHub should contain:

- source code,
- documentation,
- configuration templates,
- tests,
- small fixtures,
- dataset schemas,
- setup scripts,
- model setup/download instructions.

GitHub should not contain:

- raw CCTV videos,
- large crops,
- large datasets,
- model weights,
- generated embeddings at project scale,
- generated videos,
- runtime artifacts,
- credentials,
- private stream URLs.

## Git LFS

**Git LFS is not used for the main project data/model files in V1.**

Large/private material remains in appropriate external or local storage.

---

# 25. Naming Conventions

The following naming conventions are locked.

## Python modules/files

Use `snake_case`.

```text
tracklet_manager.py
reid_model.py
camera_worker.py
```

## Functions and variables

Use `snake_case`.

```python
load_model()
camera_id
embedding_vector
```

## Classes

Use PascalCase.

```python
CameraWorker
TrackletManager
ReIDModel
```

## Constants

Use `UPPER_SNAKE_CASE`.

```python
DEFAULT_THRESHOLD
MAX_TRACK_AGE
```

## Directories

Use lowercase.

```text
detection/
tracking/
reid/
```

## YAML configuration files

Use lowercase `snake_case`.

```text
models.yaml
cameras.yaml
database.yaml.example
```

## Notebooks

Use numbering plus a descriptive name.

```text
01_detection_demo.ipynb
01_osnet_baseline.ipynb
02_osnet_campus_test.ipynb
```

## Experiment directories

Use descriptive names.

```text
osnet_baseline_001/
campus_osnet_finetune_001/
```

---

# 26. Git Branch Naming

Branch names must include the **team member name**, followed by the branch type, followed by a short description.

Pattern:

```text
<member>/<type>/<short-description>
```

Examples:

```text
fayas/feat/osnet-baseline
fayas/fix/api-validation
fayas/docs/update-reid-plan
fayas/chore/update-dependencies

jeswin/feat/bytetrack-pipeline
jeswin/fix/tracklet-gap-handling
jeswin/docs/update-tracking-notes

bhagya/feat/postgres-observation-model
bhagya/fix/vector-query
bhagya/docs/update-database-guide

sreenitha/feat/streamlit-search
sreenitha/fix/search-filter
sreenitha/chore/test-fixtures
```

Supported branch types:

```text
feat
fix
docs
chore
```

The member prefix makes branch ownership visible while keeping the purpose clear.

---

# 27. Git Branch Structure

The project uses:

```text
main
  ↑
development
  ↑
member feature/fix branches
```

More explicitly:

```text
main
  ↑
development
  ↑
fayas/feat/...
jeswin/feat/...
bhagya/feat/...
sreenitha/feat/...
```

Rules:

- No direct pushes to `main`.
- PRs normally target `development`.
- At least one teammate reviews each meaningful PR.
- `main` represents stable project states.
- Issues define work.
- PRs should reference their corresponding issue.
- Documentation changes also use PRs.
- Large generated files must not enter source-control history.

---

# 28. Commit Message Convention

Use concise conventional prefixes.

```text
feat:
fix:
docs:
test:
refactor:
chore:
```

Examples:

```text
feat: add YOLOv8 detector wrapper
feat: add OSNet embedding service
fix: handle expired tracklets
docs: update repository setup guide
test: add identity manager tests
refactor: separate storage repositories
chore: update development dependencies
```

Commits should describe the actual change, not the issue number alone.

---

# 29. Pull Request Rules

Every meaningful feature/fix should be submitted through a PR.

Expected flow:

```text
GitHub Issue
     ↓
Create member branch
     ↓
Implement
     ↓
Run checks
     ↓
Open PR → development
     ↓
Teammate review
     ↓
Resolve comments
     ↓
Merge
```

Before opening a PR:

```bash
black app tests scripts
ruff check app tests scripts
pytest
```

Contributor checklist:

```text
[ ] Code formatted
[ ] Ruff passes
[ ] Tests pass
[ ] No secrets committed
[ ] No raw/large data committed
[ ] Documentation updated when necessary
[ ] PR references the issue
```

---

# 30. Code Quality Rules

V1 standards:

## Formatting

Use Black.

```bash
black app tests scripts
```

## Linting

Use Ruff.

```bash
ruff check app tests scripts
```

## Testing

Use Pytest.

```bash
pytest
```

## Type hints

Use practical type hints on important interfaces.

Example:

```python
def extract_embedding(image: np.ndarray) -> np.ndarray:
    ...
```

Mypy is not mandatory for V1.

The priority is readable, testable, correctly separated code rather than maximum static-typing strictness before the architecture is stable.

---

# 31. Import and Module Rules

Keep dependencies flowing in a predictable direction.

Preferred high-level direction:

```text
core
 ↑
domain modules
 ↑
pipeline/services
 ↑
api/ui
```

Avoid situations where:

```text
storage imports UI
UI imports tracking internals
detection imports database internals
```

A model implementation should return a clean project-level representation rather than forcing every downstream module to understand framework-specific objects.

---

# 32. What Goes Where?

| Item | Correct Location |
|---|---|
| FastAPI route | `app/api/` |
| SQLAlchemy repository | `app/storage/` |
| Alembic migration | `alembic/versions/` |
| YOLOv8 wrapper | `app/detection/` |
| ByteTrack integration | `app/tracking/` |
| OSNet embedding code | `app/reid/` |
| Camera worker orchestration | `app/pipeline/` |
| Cross-camera matching | `app/association/` |
| Global anonymous IDs | `app/identity/` |
| Streamlit page | `app/ui/` |
| Shared config loading | `app/core/` |
| Dataset preparation script | `scripts/data/` |
| Offline frame extraction | `scripts/processing/` |
| Re-ID experiment | `notebooks/03_reid/` |
| Unit test | `tests/unit/` |
| Small test image | `tests/fixtures/` |
| Raw CCTV | `data/raw/` |
| Generated person crops | `data/crops/` |
| Annotation files | `data/annotations/` |
| Model weights | External/local `models/` storage |
| System architecture | `docs/architecture/` |
| Scope decisions | `archive/project-history/planning/` |
| Architecture decision | `docs/decisions/ADRs/` |
| Local setup guide | `docs/guides/` |
| Generated evaluation output | `artifacts/` |

---

# 33. What Does NOT Belong in `app/`?

Do not place these in application source:

- raw videos,
- datasets,
- large model weights,
- experiment notebooks,
- exported charts,
- generated videos,
- temporary logs,
- personal notes,
- credentials.

`app/` should contain reusable project source code.

---

# 34. What Does NOT Belong in `docs/`?

Do not use documentation folders as a replacement for actual implementation.

Example:

```text
Wrong:
docs/detection/yolov8.py

Correct:
app/detection/detector.py
```

Documentation describes implementation; source code implements it.

---

# 35. V1 Module Boundary

Only create active modules for functionality actually implemented in V1.

Current V1 modules:

```text
core
detection
tracking
reid
pipeline
association
identity
storage
api
ui
utils
```

Do **not** create unused active V2/V3 modules such as:

```text
topology/
pose/
quality/
motion/
temporal/
```

before those capabilities are actually being implemented.

When a later phase starts, its module can be introduced with the related issue and documentation.

This keeps the V1 repository honest and prevents empty architecture folders from implying completed functionality.

---

# 36. Dataset and Privacy Rules

The project deals with campus CCTV/person imagery, so the repository must separate source code from sensitive data.

Never commit:

- raw campus CCTV footage,
- uncontrolled person images,
- personal identifying information,
- private camera credentials,
- stream passwords,
- access tokens.

Use anonymous identifiers for project data where needed.

Example:

```text
Person_001
Person_002
CAM_01
CAM_02
```

Dataset access procedures should be documented in:

```text
docs/guides/dataset_setup.md
data/README.md
```

---

# 37. Suggested Initial Empty Files

When creating the skeleton, add lightweight package markers so the intended structure is visible.

Examples:

```text
app/core/__init__.py
app/detection/__init__.py
app/tracking/__init__.py
app/reid/__init__.py
app/pipeline/__init__.py
app/association/__init__.py
app/identity/__init__.py
app/storage/__init__.py
app/api/__init__.py
app/ui/__init__.py
app/utils/__init__.py
```

The same principle applies to test packages where needed.

Do not fill the repository with placeholder implementation code merely to make folders appear complete.

---

# 38. Initial Development Sequence

Once Issue 4 is accepted, repository implementation should proceed in this order:

```text
1. Create repository tree
        ↓
2. Create Python 3.11 virtual environment
        ↓
3. Add requirements files
        ↓
4. Add .gitignore and .env.example
        ↓
5. Add configs/
        ↓
6. Add Docker Compose
        ↓
7. Start PostgreSQL + pgvector
        ↓
8. Create FastAPI skeleton
        ↓
9. Add SQLAlchemy configuration
        ↓
10. Initialize Alembic
        ↓
11. Add initial DB schema
        ↓
12. Add basic health API
        ↓
13. Add Streamlit skeleton
        ↓
14. Add native ML pipeline
        ↓
15. Integrate YOLOv8
        ↓
16. Integrate ByteTrack
        ↓
17. Integrate OSNet
        ↓
18. Send observations through FastAPI
        ↓
19. Persist observations + embeddings
        ↓
20. Implement V1 association
        ↓
21. Implement anonymous global identity
        ↓
22. Add basic search/UI
```

This order establishes the environment and data boundary before model development becomes deeply coupled to the repository.

---

# 39. Team Working Model

The repository is shared by all four members.

Suggested ownership is **work-based**, not permanent folder ownership.

Examples of parallel work:

```text
Member A → detection/re-ID work
Member B → tracking/pipeline work
Member C → storage/API work
Member D → UI/evaluation/documentation work
```

These are examples of concurrent work allocation, not permanent ownership.

A feature that crosses multiple modules should use one PR with clearly described changes or a small sequence of coordinated PRs.

No member should directly modify another member's branch.

---

# 40. Definition of Done for Issue 4

Issue 4 is complete when all of the following are true:

```text
[ ] Repository structure exists
[ ] Python 3.11 is the documented runtime
[ ] venv + pip setup is documented
[ ] requirements.txt exists
[ ] requirements-dev.txt exists
[ ] .gitignore is configured
[ ] .env.example exists
[ ] YAML configuration structure exists
[ ] Docker Compose structure exists
[ ] PostgreSQL + pgvector service is defined
[ ] FastAPI backend service is defined
[ ] Streamlit UI service is defined
[ ] ML worker is documented as native initially
[ ] SQLAlchemy is selected
[ ] Alembic is selected
[ ] FastAPI is the worker → database boundary
[ ] pgvector is the V1 vector-search solution
[ ] OSNet is the V1 Re-ID baseline
[ ] CLIP-ReID migration path is documented
[ ] YOLOv8 is the V1 detector
[ ] ByteTrack is the V1 tracker
[ ] Documentation tree is defined
[ ] Data/model/artifact exclusion policy is defined
[ ] Git branch naming is defined
[ ] Member-prefixed branches are defined
[ ] Commit convention is defined
[ ] PR workflow is defined
[ ] Black/Ruff/Pytest checks are defined
[ ] Team knows where different types of work belong
```

---

# 41. Final V1 Environment Picture

```text
                           GitHub
                             │
                    ┌────────┴────────┐
                    │                 │
                 main           development
                                      │
                        member feature/fix branches
                                      │
                                      ▼
                              Python 3.11 Code
                                      │
              ┌───────────────────────┼───────────────────────┐
              │                       │                       │
         Native ML Worker          FastAPI                 Streamlit
              │                       │                       │
       YOLOv8 + ByteTrack             │                       │
              │                       │                       │
            OSNet                     ▼                       │
              │                  SQLAlchemy                   │
              │                       │                       │
              └──────────────► PostgreSQL + pgvector ◄────────┘
                                      │
                                      ▼
                         Observations / Embeddings /
                           Anonymous Identities
```

The resulting V1 development environment separates:

```text
Research / notebooks
        from
Reusable application code
        from
Database infrastructure
        from
Sensitive/large data
        from
Generated artifacts
```

This structure is the V1 implementation baseline. Changes to these conventions should be made through an explicit issue/PR rather than informal repository restructuring.
