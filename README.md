# Topology-Aware Multi-Camera Person Re-Identification

A research-scale system for detecting and tracking people independently across multiple fixed cameras, generating full-body Re-ID representations, associating observations across cameras, and maintaining anonymous global identities.

## Current Status

The repository foundation is implemented and ready for target-machine acceptance. The current repository does not yet contain the V1 computer-vision pipeline; feature implementation begins after the foundation checks pass.

## New Contributor Path

1. Read the [V1 scope](docs/planning/01_scope_and_v1_definition.md) and confirm the task is in scope.
2. Read the [system architecture](docs/architecture/system_architecture.md) and [module interfaces](docs/architecture/module_interfaces.md).
3. Complete the [development setup](docs/guides/development_setup.md) on the target machine.
4. Run the foundation checks and record any environment-specific fixes.
5. Read the short [V1 implementation roadmap](docs/guides/implementation_roadmap.md), then use the [detailed V1 incremental implementation plan](docs/planning/07_v1_incremental_implementation_plan.md) for the selected issue.
6. Pick an issue, identify its owning package, and create a focused branch.
7. Implement the issue with tests, documentation, and the acceptance criteria stated in the issue.

## Implementation Status

| Area | Status |
|---|---|
| Configuration loading | Implemented foundation |
| FastAPI health endpoint | Implemented foundation |
| SQLAlchemy session boundary | Implemented foundation |
| Alembic baseline | Implemented foundation |
| PostgreSQL and pgvector Compose service | Configured; requires target-machine validation |
| Streamlit health shell | Implemented foundation |
| Domain database schema | Not implemented |
| Video ingestion | Not implemented |
| Person detection | Not implemented |
| Camera-local tracking | Not implemented |
| Representative observations and crops | Not implemented |
| OSNet embedding generation | Not implemented |
| Vector ingestion and search API | Not implemented |
| Cross-camera association | Not implemented |
| Anonymous global identity history | Not implemented |
| Functional search UI | Not implemented |

## V1 Scope

V1 is an offline multi-camera person Re-ID baseline:

```text
Recorded video
  -> person detection
  -> camera-local tracking
  -> tracklets
  -> representative observations
  -> OSNet embeddings
  -> PostgreSQL + pgvector search
  -> appearance-based cross-camera association
  -> anonymous global identities
  -> basic camera and timestamp history
```

V1 includes recorded video, camera metadata, source timestamps, person-only detection, ByteTrack camera-local tracking, representative crops, full-body OSNet embeddings, explainable appearance matching, anonymous global IDs, and measurable evaluation.

V1 does not include learned camera topology, topology-constrained search, quality-aware fusion, pose or motion matching, dynamic graph updates, face recognition, named-person identification, LLM search, or production-scale deployment.

## Locked Foundation Stack

| Area | Choice |
|---|---|
| Runtime | Python 3.11 |
| Environment | `venv` and `pip` |
| Detection | Ultralytics YOLOv8 |
| Tracking | ByteTrack |
| Re-ID baseline | OSNet |
| API | FastAPI |
| Database access | SQLAlchemy |
| Migrations | Alembic |
| Database and vectors | PostgreSQL + pgvector |
| UI | Streamlit |
| Processing | OpenCV, NumPy, PyTorch |
| Testing | Pytest |
| Formatting | Black |
| Linting | Ruff |
| Infrastructure | Docker Compose |

The ML worker initially runs in the native Python environment. PostgreSQL, the backend, and the UI are reproducible Docker services. Model weights, CCTV data, generated crops, embeddings, and secrets remain outside Git.

## Documentation

- [ProjectDemo1 faculty demonstration plan](docs/planning/projectdemo1_faculty_demo_plan.md)
- [Repository skeleton plan](docs/planning/06_repository_skeleton_implementation_plan.md)
- [V1 incremental implementation plan](docs/planning/07_v1_incremental_implementation_plan.md)
- [V1 scope and definition](docs/planning/01_scope_and_v1_definition.md)
- [Technology stack and architecture](docs/planning/03_technology_stack_and_architecture.md)
- [Repository and environment setup](docs/planning/04_repository_and_environment_setup.md)
- [Evaluation and definition of done](docs/planning/05_evaluation_and_definition_of_done.md)
- [Git and GitHub workflow](docs/guides/GIT_GITHUB_WORKFLOW.md)
- [Development setup and first run](docs/guides/development_setup.md)
- [V1 implementation roadmap](docs/guides/implementation_roadmap.md)

Architecture documents, requirements, guides, research notes, and ADRs belong under `docs/`. The root README stays focused on orientation and repeatable setup.

## Initial Setup

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Linux or WSL:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
cp .env.example .env
```

Do not commit `.env`. It is a local template copy for machine-specific values.

## Foundation Checks

The completed repository foundation will support these checks:

```text
python scripts/setup/check_environment.py
pytest
ruff check .
black --check .
docker compose config
```

The complete target-machine setup, Docker, migration, testing, troubleshooting, and acceptance procedure is documented in [development_setup.md](docs/guides/development_setup.md).

## Current API Surface

Implemented endpoint:

- `GET /health`

Planned endpoints:

- camera and session metadata;
- tracklet ingestion;
- observation ingestion;
- embedding ingestion;
- vector search;
- anonymous identity history.

## Repository Map

```text
app/          Reusable application modules and domain boundaries
configs/      Non-secret YAML project configuration
data/         Local/private source and derived data; see data/README.md
models/       Model acquisition instructions; weights stay external
docker/       Backend, UI, and PostgreSQL container definitions
scripts/      Repeatable setup, data, processing, and evaluation commands
notebooks/    Exploration and visual analysis only
alembic/      Reviewed database schema migrations
tests/        Unit, integration, and small fixtures
docs/         Planning, architecture, requirements, research, decisions, and guides
artifacts/    Local generated outputs; only its README is tracked
```

## Team Workflow

Work is organized through GitHub Issues, feature or experiment branches, and reviewed pull requests. Do not push directly to `main`. Each meaningful change should include focused tests or validation and update documentation when its contract changes.

See [GIT_GITHUB_WORKFLOW.md](docs/guides/GIT_GITHUB_WORKFLOW.md) for branch naming, issue structure, review, and merge rules.

## Working on an Issue

For a typical feature such as camera metadata validation:

1. Read the issue, module interface document, and relevant V1 plan section.
2. Create a branch such as `feature/camera-metadata-validation`.
3. Implement the contract in the owning `app/` package.
4. Add focused tests under `tests/unit/` or `tests/integration/`.
5. Update configuration or documentation if the contract changes.
6. Run `pytest`, `ruff check app scripts tests`, and `black --check app scripts tests`.
7. Open a pull request describing the implementation and validation evidence.

Issues should identify the primary package, related packages, files likely to change, and explicit out-of-scope areas. Use the repository issue template when creating new work.
