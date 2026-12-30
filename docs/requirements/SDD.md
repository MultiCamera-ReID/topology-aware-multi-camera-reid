# Software Design Description

## Design baseline

The system uses independent camera-local processing paths feeding a centralized identity layer. Native Python workers perform ML processing, while FastAPI owns the application boundary and PostgreSQL with pgvector owns persistent metadata and vectors.

## Layering

- Configuration: YAML templates plus environment overrides.
- API: FastAPI routes and request/response schemas.
- Storage: SQLAlchemy engine, sessions, repositories, and Alembic migrations.
- Processing: detector, tracker, observation, and embedding adapters.
- Association: baseline appearance candidate retrieval and matching.
- Identity: anonymous global identity assignment.
- UI: Streamlit client using the API boundary.

## Persistence design

The foundation migration creates no domain tables. Feature work must introduce domain entities through reviewed migrations. Candidate entities include cameras, video sources, tracklets, observations, embeddings, associations, and global identities.

## Operational design

PostgreSQL runs with pgvector through Compose. Backend and UI startup depend on health checks. ML workers initially run natively and do not require a GPU container.

## Design constraints

The design must not couple package imports to model loading, database connectivity, or UI startup. Keep topology switchable for controlled experiments. See [contracts and failure handling](../../archive/project-history/planning/scout_foundation_and_evaluation.md).

```mermaid
flowchart LR
  A[Independent training data, final step] --> B[CLIP-ReID prompts and encoder]
  L[Camera calibration and geometry] --> C[Directed graph and travel times]
  D[Recorded videos] --> E[YOLO and ByteTrack per camera]
  E --> F[Tracklet crops and embeddings]
  M[Frozen CLIP] --> F
  B --> F
  F --> G[FastAPI]
  G <--> H[(PostgreSQL and pgvector)]
  G --> I[Candidate scoring and identity resolution]
  C --> I
  I --> G
  J[Streamlit] <--> G
  G --> K[Offline scoring against held-out labels]
```
