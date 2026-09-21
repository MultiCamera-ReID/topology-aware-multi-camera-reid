# V1 Implementation Roadmap

This is the short execution guide for contributors. The detailed technical plan remains in [07_v1_incremental_implementation_plan.md](../planning/07_v1_incremental_implementation_plan.md). Use this page to decide what to implement next; use the detailed plan for contracts, tests, and exit gates.

## Where We Are Now

The repository skeleton is complete. The working foundation currently includes:

- configuration loading and environment templates;
- FastAPI with `GET /health`;
- SQLAlchemy session and metadata boundaries;
- Alembic baseline migration;
- Docker Compose services for PostgreSQL/pgvector, backend, and UI;
- Streamlit health-check shell;
- setup, test, formatting, and linting entry points.

The computer-vision pipeline and domain database schema are not implemented yet.

Before feature implementation, run the acceptance procedure in [development_setup.md](development_setup.md) on the target machine. Do not treat the foundation as accepted until the environment, tests, Compose services, health endpoint, migration, and pgvector checks pass.

## Implementation Order

### Milestone 1: Data contracts and storage foundation

**Detailed phases:** 1-2

Implement first:

- shared representations for cameras, sessions, frames, detections, tracklets, observations, embeddings, matches, identities, and evaluation runs;
- validation rules and serialization tests;
- SQLAlchemy models and reviewed Alembic migrations;
- camera registry and dataset metadata conventions;
- development/validation/final-test split documentation.

**Primary packages:** `app/core/`, `app/storage/`, `app/api/`

**First issue:** `Define V1 domain contracts and initial database schema`

**Done when:** a synthetic camera-to-embedding-to-identity record chain can be stored and read back unambiguously.

### Milestone 2: Deterministic perception inputs

**Detailed phases:** 3-6

Implement in order:

1. recorded-video input adapter;
2. person detection adapter;
3. camera-local ByteTrack adapter;
4. tracklet and representative-observation/crop generation.

**Primary packages:** `app/pipeline/`, `app/detection/`, `app/tracking/`, `scripts/processing/`

**Done when:** every representative crop can be traced to a video, camera, session, frame, timestamp, bounding box, and local tracklet.

### Milestone 3: Re-ID and searchable embeddings

**Detailed phases:** 7-8

Implement:

- model-independent Re-ID interface;
- OSNet preprocessing and inference;
- normalized embedding manifests;
- embedding metadata and pgvector storage;
- FastAPI ingestion and similarity-search endpoints.

**Primary packages:** `app/reid/`, `app/storage/`, `app/api/`

**Done when:** a known embedding can be submitted through FastAPI and retrieved with the expected metadata, ranking, and filters.

### Milestone 4: Association and anonymous identity history

**Detailed phases:** 9-10

Implement:

- explainable appearance-based candidate matching;
- validation-selected thresholds;
- auditable match decisions;
- anonymous global identity creation and linking;
- camera and timestamp history.

**Primary packages:** `app/association/`, `app/identity/`, `app/storage/`, `app/api/`

**Done when:** synthetic accepted, rejected, uncertain, and different-person cases behave deterministically without confusing local track IDs with global IDs.

### Milestone 5: End-to-end validation and demonstration

**Detailed phases:** 11-15

Implement and validate:

- complete offline multi-camera processing;
- frozen evaluation reports and error analysis;
- Streamlit query and identity-history demonstration;
- clean-environment packaging and final handoff.

**Primary packages:** `app/ui/`, `scripts/evaluation/`, `scripts/processing/`, `docs/`

**Done when:** a clean target machine can reproduce the documented V1 demonstration and its reported results.

## Rules for Every Issue

Each implementation issue must specify:

- one primary owning package;
- input and output contracts;
- files or modules expected to change;
- tests or evaluation evidence;
- configuration and migration impact;
- explicit out-of-scope work.

For every milestone:

1. Work from a feature branch.
2. Keep raw data, private annotations, model weights, embeddings, crops, and generated outputs outside Git.
3. Add or update tests with the implementation.
4. Add an Alembic migration for shared schema changes.
5. Keep ML workers communicating through FastAPI rather than directly through PostgreSQL.
6. Stop and review the milestone exit gate before starting the next one.

## What Not to Implement Yet

Do not begin with topology learning, quality fusion, pose, motion, dynamic graph updates, face recognition, named identities, LLM search, or production deployment. These are outside the V1 baseline.

Do not add fake implementations to placeholder packages. A package should become active only when its issue is being implemented and its contract is testable.

## First Three Issues

Create and complete these in order:

1. **Foundation acceptance on the target machine**
   - Run the commands in [development_setup.md](development_setup.md).
   - Record the environment and any fixes.
2. **Define V1 domain contracts and initial database schema**
   - Add shared schemas, SQLAlchemy models, migrations, and synthetic persistence tests.
3. **Define dataset and camera metadata foundation**
   - Add camera/session metadata rules, split manifests, and validation fixtures without adding private data.

After these three issues pass review, begin deterministic video ingestion.
