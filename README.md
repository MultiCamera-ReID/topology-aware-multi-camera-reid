# Topology-Aware Multi-Camera Person Re-Identification

See the [repository layout and release documentation](docs/guides/REPOSITORY_LAYOUT.md).

A research-scale system for detecting and tracking people independently across multiple fixed cameras, generating full-body Re-ID representations, associating observations across cameras, and maintaining anonymous global identities.

## Start here

**[Open the PersonReId master roadmap and implementation plan](docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md)** for the current stage, next action and complete delivery order through release.

[What works today](docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#existing-product) · [All 20 features](docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#all-20-product-features) · [Current improvement checklist](docs/architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements) · [Detailed requirements](docs/guides/FINAL_PRODUCT_FEATURES.md)

Open the [camera grid](docs/guides/camera_grid.md) for the React frontend, recorded previews and verification steps. Streamlit remains available for search, topology and offline playback.

For historical research context, see the [archived SCOUT plan](archive/project-history/planning/scout_clipreid.md) and [Phase 0 setup and evaluation protocol](archive/project-history/planning/scout_foundation_and_evaluation.md). The foundation runs independently of SCOUT. Run the [frozen appearance benchmark](archive/project-history/planning/appearance_baseline.md) locally. Member B can follow the [private GPU quick start](docs/guides/clipreid_gpu_walkthrough.md) in parallel. Keep the running application on the frozen baseline. See the [optional CLIP-ReID integration guide](docs/architecture/CLIPREID_EPOCH5_INTEGRATION.md) for the review-only epoch 5 trial and rollback.

See the [Phase 4 topology evaluation](archive/project-history/planning/camera_geometry_and_timing.md) for the camera graph, five retrieval variants and local interactive report.

Run the [Phase 5 automatic pipeline](docs/guides/automatic_camera_processing.md) or review the [eight-camera validation results](archive/project-history/planning/automatic_tracking_results.md).

See the [Phase 5.1 detector comparison](archive/project-history/planning/detector_selection_results.md) for the five validation variants, runtime and descriptor coverage.

The [Phase 5.2 full validation](archive/project-history/planning/full_tracking_validation.md) covers all 14,400 frames and identifies the Phase 6 inputs and exclusions.

See [Phase 6 global identity results](archive/project-history/planning/global_identity_resolution.md) for association, private journey review, validation metrics and reproduction.

See [Phase 6.1 accuracy analysis](archive/project-history/planning/identity_accuracy_analysis.md) for the spatial experiments, precision tradeoff and two local journey viewers.

Use the [Phase 7 execution guide](docs/guides/local_execution_and_api.md) to register a run, start a native worker and inspect results. See the [database and API validation report](archive/project-history/planning/storage_and_api_results.md).

## Implementation Status

| Area | Status |
|---|---|
| Configuration loading | Implemented foundation |
| FastAPI health endpoint | Implemented foundation |
| SQLAlchemy session boundary | Implemented foundation |
| Alembic migrations | Phase 7 schema and pgvector extension |
| PostgreSQL and pgvector Compose service | Verified locally with backup and restore |
| Streamlit operations | Run status, gallery search, crops and identity history |
| Domain database schema | 12 tables with run-scoped constraints |
| Video ingestion | SCOUT JPEG sequences and recorded video |
| Person detection | YOLOv8n default and YOLOv8s comparison, human class only |
| Camera-local tracking | ByteTrack with per-camera state |
| Representative observations and crops | Up to three observations per local track |
| Frozen CLIP embedding generation | Verified on SCOUT validation crops |
| Vector ingestion and search API | Transactional ingestion and exact cosine retrieval |
| Cross-camera association | Five offline variants evaluated on SCOUT validation |
| Anonymous global identity history | Verified memberships, journey export and local viewer |
| Search UI | Local annotated-view browser available |

## V1 Scope

V1 is an offline multi-camera person Re-ID baseline:

```text
Recorded video
  -> person detection
  -> camera-local tracking
  -> tracklets
  -> representative observations
  -> CLIP-ReID embeddings
  -> PostgreSQL + pgvector search
  -> appearance-based cross-camera association
  -> anonymous global identities
  -> basic camera and timestamp history
```

V1 includes recorded video, camera metadata, source timestamps, person-only detection, ByteTrack camera-local tracking, representative crops, full-body CLIP-ReID embeddings, explainable appearance matching, anonymous global IDs, and measurable evaluation.

The final SCOUT study compares the appearance baseline with directed camera topology and travel-time scoring. Exclusions include quality-aware fusion, pose or motion matching, dynamic graph updates, face recognition, named-person identification, LLM search, or production-scale deployment.

## Locked Foundation Stack

| Area | Choice |
|---|---|
| Runtime | Python 3.11 |
| Environment | `venv` and `pip` |
| Detection | Ultralytics YOLOv8 |
| Tracking | ByteTrack |
| Re-ID baseline | CLIP-ReID |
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

## Setup

Use the [tested environment instructions](archive/project-history/planning/scout_foundation_and_evaluation.md). Older plans 01?07 describe earlier milestones. The [SRS](docs/requirements/SRS.md), [SDD](docs/requirements/SDD.md) and [model decision](docs/decisions/ADRs/0005-scout-clip-reid.md) define the current direction.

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
