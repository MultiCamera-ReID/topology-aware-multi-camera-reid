# System Architecture

## Status legend

- **Implemented now:** repository foundation and service boundaries.
- **Planned next:** V1 components that will be added through reviewed issues.
- **Deferred:** research or product features outside the current V1 baseline.

## V1 architecture

V1 is an offline-first, multi-camera person Re-ID baseline:

```text
recorded videos
  -> camera-local detection
  -> camera-local tracking
  -> representative observations
  -> full-body Re-ID embeddings
  -> FastAPI data boundary
  -> PostgreSQL and pgvector
  -> appearance-based cross-camera association
  -> anonymous global identities
```

Each camera has an independent local processing path. The shared identity layer combines observations from all registered cameras. Local track IDs and anonymous global IDs are different identifiers.

## Service boundaries

- Native ML worker: detection, tracking, observation selection, and embedding extraction.
- FastAPI backend: application data boundary and future query/API contracts.
- PostgreSQL with pgvector: structured metadata and vector storage.
- Streamlit: placeholder demonstration client; it does not access PostgreSQL directly.

The FastAPI health shell and SQLAlchemy/Alembic boundaries are implemented now. The detector, tracker, Re-ID, association, and identity services are planned next and currently contain package placeholders only.

## Locked V1 decisions

V1 uses Python 3.11, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, YOLOv8 person detection, ByteTrack, OSNet full-body embeddings, and Docker Compose for foundation services.

## Deferred work

Topology learning, quality-aware fusion, pose and motion features, dynamic graph updates, real-time processing, face recognition, named-person identification, and LLM search are outside the foundation and V1 baseline.
