# Repository Skeleton Implementation Plan

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Scope:** Repository, environment, and development-foundation setup only  
**Status:** Ready for team review before implementation  
**Primary references:** `archive/project-history/planning/scope_and_definition.md`, `archive/project-history/planning/repository_and_environment_setup.md`, and `archive/project-history/planning/evaluation_and_definition_of_done.md`

## 1. Purpose

This plan defines the first implementation milestone: converting the documentation-only repository into a complete, reproducible, task-ready project skeleton.

This milestone must be completed before assigning feature implementation work to team members. It establishes the repository boundaries, configuration contracts, dependency management, Docker development services, database migration entry point, test entry points, documentation locations, and GitHub workflow support.

This plan does **not** implement the V1 computer-vision pipeline. It must not implement YOLO inference, ByteTrack behavior, OSNet inference, cross-camera matching, global identity resolution, evaluation metrics, or the Streamlit product workflow. It only creates the foundation those later tasks will use.

## 2. Foundation Completion Definition

The repository skeleton is complete when all of the following are true:

1. The locked directory structure from `repository_and_environment_setup.md` exists.
2. Every required source package has an importable placeholder and a clear responsibility boundary.
3. Runtime and development dependencies are declared in the two approved requirement files.
4. A developer can create the Python 3.11 virtual environment using the documented commands.
5. Docker Compose can start PostgreSQL with pgvector and the backend placeholder.
6. The backend exposes a health endpoint and can read its configuration from the environment.
7. Alembic has a valid migration entry point and can connect to the configured database.
8. The project has a tracked configuration template without secrets or private camera URLs.
9. Tests, formatting, and linting have executable entry points.
10. Data, model, and generated-artifact policies prevent large/private files from entering Git.
11. A new team member can understand how to set up the repository from the README and setup guide.
12. The skeleton passes a clean-environment smoke check and is ready for feature issues and branches.

## 3. Scope Boundary for This Milestone

### Included

- Repository directories and package boundaries.
- Root configuration and dependency files.
- Native Python 3.11 development setup documentation.
- Docker Compose foundation for PostgreSQL, backend, and UI placeholders.
- PostgreSQL plus pgvector initialization.
- FastAPI application shell and health endpoint.
- SQLAlchemy/Alembic configuration entry points.
- Streamlit application shell only.
- Test, lint, and format configuration.
- Data/model/artifact documentation and ignore rules.
- Architecture, requirements, guide, and ADR placeholders.
- GitHub issue/PR support files where useful.

### Excluded

- Detector, tracker, Re-ID, association, identity, or evaluation algorithms.
- Dataset downloads, raw videos, model weights, or generated embeddings.
- Campus annotation collection or benchmark execution.
- Fine-tuning or model comparison.
- Topology, quality, pose, motion, or advanced temporal features.
- Real-time processing or GPU worker containerization.
- Production authentication, deployment, Kubernetes, or cloud resources.
- A functional search/product UI.

## 4. Locked Decisions Applied

The skeleton must follow these decisions from the planning documents:

| Area | Foundation decision |
|---|---|
| Python | Python 3.11 |
| Environment | `venv` and `pip` |
| Runtime dependencies | `requirements.txt` |
| Development dependencies | `requirements-dev.txt` |
| API | FastAPI |
| Database access | SQLAlchemy |
| Migrations | Alembic |
| Database | PostgreSQL with pgvector |
| Container orchestration | Docker Compose |
| ML worker | Native initially, outside the first Docker GPU scope |
| UI | Streamlit placeholder; functional UI is deferred |
| Testing | Pytest |
| Formatting | Black |
| Linting | Ruff |
| Vector backend | pgvector only for V1; no FAISS in the skeleton |
| Large files | Not committed; Git LFS is not used for main project data/model files |
| API boundary | Workers communicate with FastAPI rather than directly with PostgreSQL |

## 5. Target Repository Manifest

The implementation should create the following tracked structure. Empty operational directories must contain a short `README.md` or an appropriate `.gitkeep`; Git does not track empty directories.

```text
topology-aware-multi-camera-reid/
├── README.md
├── .gitignore
├── .env.example
├── requirements.txt
├── requirements-dev.txt
├── docker-compose.yml
├── docker/
│   ├── backend/Dockerfile
│   ├── ui/Dockerfile
│   └── postgres/init/
├── configs/
│   ├── app.yaml
│   ├── cameras.yaml
│   ├── models.yaml
│   └── database.yaml.example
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
│   ├── decisions/ADRs/
│   └── guides/
├── app/
│   ├── __init__.py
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
├── scripts/
│   ├── setup/
│   ├── data/
│   ├── processing/
│   └── evaluation/
├── notebooks/
│   ├── 01_detection/
│   ├── 02_tracking/
│   ├── 03_reid/
│   ├── 04_association/
│   └── experiments/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── data/
│   ├── raw/
│   ├── processed/
│   ├── crops/
│   ├── annotations/
│   └── README.md
├── models/README.md
├── alembic/
│   ├── versions/
│   └── env.py
└── artifacts/README.md
```

## 6. Implementation Phases

### Phase 1: Repository and Git safety

Create or update:

- Root `README.md` with project identity, V1 boundary, setup links, run commands, repository map, and contribution workflow.
- `.gitignore` covering Python environments/caches, `.env`, notebooks, raw and processed data, crops, model weights, videos, logs, outputs, runs, IDE files, and generated artifacts.
- `.env.example` containing placeholders only.
- `data/README.md`, `models/README.md`, and `artifacts/README.md` describing ownership, storage, naming, privacy, and retention expectations.

Checks:

- `.env` and model/video extensions are ignored.
- Documentation and lightweight schemas remain trackable.
- No credentials, private stream URLs, datasets, or weights are introduced.

### Phase 2: Dependency and configuration contracts

Create:

- `requirements.txt` with only runtime dependencies needed by the skeleton and locked V1 stack.
- `requirements-dev.txt` with Pytest, Black, Ruff, and test utilities.
- `configs/app.yaml` for non-secret application settings.
- `configs/cameras.yaml` with safe example camera metadata and no private sources.
- `configs/models.yaml` declaring the planned detector, tracker, and OSNet model identifiers without downloading weights.
- `configs/database.yaml.example` documenting the non-secret database shape.
- A configuration loader boundary under `app/core/`.

Configuration rules:

- YAML stores project configuration.
- `.env` stores secrets and machine-specific values.
- Environment variables override local connection details where appropriate.
- Model name and model version are explicit because future embeddings must not be confused with OSNet embeddings.

Checks:

- Configuration loads with placeholders in a fresh environment.
- Missing secrets fail with clear messages rather than silently using unsafe defaults.
- No module reads private configuration directly from committed files.

### Phase 3: Importable application package boundaries

Create package initializers and minimal placeholders for:

- `app/core/`: configuration, logging, and shared domain-model boundary.
- `app/detection/`: detector boundary only; no inference implementation.
- `app/tracking/`: camera-local tracking boundary only.
- `app/reid/`: model-agnostic embedding boundary only.
- `app/pipeline/`: orchestration boundary only.
- `app/association/`: V1 appearance-association boundary only.
- `app/identity/`: anonymous identity boundary only.
- `app/storage/`: database session and repository boundary.
- `app/api/`: FastAPI application and schemas boundary.
- `app/ui/`: Streamlit entry point only.
- `app/utils/`: shared non-domain utility boundary.

The placeholders should be importable and intentionally small. They must not contain fake business behavior that later code could mistake for a working pipeline.

Checks:

- `python -c "import app"` succeeds.
- The backend module can be imported without loading ML weights.
- Importing the UI does not require an active database.

### Phase 4: Backend, database, and migration foundation

Create:

- FastAPI application shell with `GET /health`.
- SQLAlchemy engine/session configuration.
- Database connection settings sourced from the environment.
- Alembic configuration and `env.py` wired to the application database metadata boundary.
- Initial pgvector extension initialization through the PostgreSQL container setup.
- A migration baseline that can be applied cleanly.
- Backend Dockerfile using Python 3.11 and the runtime dependency file.

Do not create the complete V1 domain schema in this skeleton phase unless the team explicitly treats schema bootstrap as part of the foundation issue. If included, it must be represented by reviewed Alembic migrations, not ad-hoc SQL or model-only tables.

Checks:

- PostgreSQL starts with a persistent Docker volume.
- pgvector is available in the database.
- `alembic upgrade head` succeeds against the Compose database.
- The backend health endpoint responds through the published port.
- The backend has no database password or credential embedded in its image.

### Phase 5: Compose services and UI shell

Create `docker-compose.yml` with the locked initial services:

- `postgres`: pgvector-enabled PostgreSQL with health check and persistent volume.
- `backend`: FastAPI placeholder connected to the Compose network.
- `ui`: Streamlit placeholder that calls or links to the backend boundary, without implementing search or identity logic.

Create `docker/ui/Dockerfile` and the minimal Streamlit entry point.

The native ML worker is intentionally not a required Compose service in this phase. It will run in the local Python environment during model development and later may be containerized after the worker pipeline is stable.

Checks:

- `docker compose config` succeeds.
- Services use environment-based configuration.
- Startup ordering uses health/readiness behavior rather than assuming the database is immediately ready.
- The backend and UI images build without raw data or model weights.

### Phase 6: Development documentation and architecture placeholders

Create concise documents at the locations already reserved by the setup plan:

- `docs/guides/development_setup.md`
- `docs/guides/dataset_setup.md`
- `docs/guides/contribution_guide.md`
- `docs/architecture/system_architecture.md`
- `docs/architecture/data_flow.md`
- `docs/architecture/module_interfaces.md`
- `docs/requirements/SRS.md` placeholder or initial V1 requirements outline.
- `docs/requirements/SDD.md` placeholder or initial foundation design outline.
- Initial ADRs for Python 3.11, PostgreSQL/pgvector, FastAPI data boundary, and OSNet V1 baseline where the team has approved those decisions.

Documentation must clearly distinguish:

- locked V1 foundation decisions,
- decisions still requiring team/faculty sign-off,
- future V2/V3 research features,
- and work intentionally not implemented in the skeleton.

### Phase 7: Test, lint, format, and setup entry points

Create:

- Pytest configuration and a first unit test for configuration loading or health behavior.
- An integration-test marker and a database integration test boundary that can be enabled when Docker is running.
- `scripts/setup/check_environment.py` to report Python, package, Docker, and configuration readiness without downloading data.
- Placeholder script entry points under `scripts/data/`, `scripts/processing/`, and `scripts/evaluation/` with clear usage text, not fake metrics or processing.
- Black and Ruff configuration consistent with the repository style.

Checks:

- Unit tests pass without Docker, GPU, datasets, or model weights.
- Integration tests are clearly separated and skipped or marked when infrastructure is unavailable.
- Ruff and Black run against the intended source/test paths.
- The environment check gives actionable failure messages.

### Phase 8: Skeleton acceptance and handoff

Run the clean-start verification sequence:

1. Clone or use a clean checkout.
2. Create a Python 3.11 virtual environment.
3. Install runtime and development requirements.
4. Run the environment check.
5. Run unit tests, Ruff, and Black check.
6. Validate `docker compose config`.
7. Start PostgreSQL, backend, and UI.
8. Verify the backend health endpoint.
9. Apply Alembic migrations.
10. Verify the pgvector extension.
11. Stop the stack and confirm the database volume remains persistent.
12. Confirm `git status` contains no generated secrets, data, weights, caches, or runtime outputs.

Only after this sequence passes should the team create feature issues and assign implementation work.

## 7. File Responsibility Rules

| Location | Rule |
|---|---|
| `app/` | Reusable application code and domain boundaries; no notebook-only logic |
| `scripts/` | Repeatable command-line operations; no core business logic |
| `notebooks/` | Exploration and visual analysis; reusable code must move to `app/` |
| `tests/` | Automated verification and small fixtures only |
| `configs/` | Non-secret project configuration |
| `.env` | Local secrets and machine-specific values; never committed |
| `data/` | Local/private source and derived data; only documentation/schema tracked |
| `models/` | Model instructions and metadata; weights remain external/local |
| `artifacts/` | Generated outputs; only the README is tracked initially |
| `alembic/` | Reviewed database schema history |
| `docs/` | Planning, requirements, architecture, research, decisions, and guides |

## 8. Task Assignment Readiness

After the skeleton PR is merged, create separate issues rather than assigning unfinished foundation work informally. The first feature issues may cover:

- camera/video metadata contract,
- database domain schema migration,
- detector adapter,
- ByteTrack adapter,
- observation/crop pipeline,
- OSNet embedding adapter,
- pgvector repository and search,
- baseline association and identity services,
- evaluation harness,
- Streamlit demonstration.

Each issue must state its input/output contract, tests, documentation impact, and acceptance criteria. Each issue must use a branch and pull request according to `docs/guides/GIT_GITHUB_WORKFLOW.md`.

## 9. Risks and Controls

| Risk | Control in the skeleton plan |
|---|---|
| Dependencies differ across machines | Declare them in requirement files and document Python/GPU differences |
| ML packages slow or break backend setup | Keep ML worker native and keep backend imports lightweight |
| Secrets or CCTV data enter Git | Enforce `.gitignore`, templates, and a clean-status check |
| Schema changes bypass review | Require Alembic migrations for shared database changes |
| UI becomes an accidental second backend | Keep Streamlit behind FastAPI and make it a placeholder |
| Future research leaks into V1 | Record V1 boundaries in README and architecture documents |
| Empty directories disappear | Track concise README files or `.gitkeep` files intentionally |
| Docker works only by startup luck | Add health checks and verify the Compose stack from a clean start |
| Skeleton appears complete but is not runnable | Require the full acceptance sequence before task assignment |

## 10. Final Deliverables of the Foundation PR

The foundation work is complete only when the PR contains:

- the full locked directory skeleton;
- root setup/configuration/dependency files;
- safe ignore and secret templates;
- importable application package boundaries;
- FastAPI health shell;
- SQLAlchemy/Alembic entry points;
- PostgreSQL/pgvector Compose service;
- backend and UI Dockerfiles;
- Streamlit placeholder;
- test, lint, format, and environment-check entry points;
- data/model/artifact instructions;
- architecture and developer-guide placeholders;
- validation evidence for the clean-start sequence;
- no raw data, weights, credentials, or generated outputs.

This foundation PR is the project-start gate. It is the point at which the repository becomes ready for parallel team development; it is not the V1 implementation itself.