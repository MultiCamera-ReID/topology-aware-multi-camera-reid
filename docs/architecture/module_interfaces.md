# Module Interfaces

## Status legend

- **Foundation present:** the package or boundary exists and has limited working behavior.
- **Placeholder:** the package exists for ownership and future implementation, but does not perform its V1 task.

## Application boundaries

| Module | Responsibility | V1 foundation status |
|---|---|---|
| `app.detection` | Person detector adapter boundary | Placeholder |
| `app.tracking` | Camera-local tracker boundary | Placeholder |
| `app.reid` | Model-agnostic embedding boundary | Placeholder |
| `app.pipeline` | Processing orchestration boundary | Placeholder |
| `app.association` | Appearance-based cross-camera association | Placeholder |
| `app.identity` | Anonymous global identity boundary | Placeholder |
| `app.storage` | SQLAlchemy session and repository boundary | Foundation present |
| `app.api` | FastAPI application and API schemas | Health shell present |
| `app.ui` | Streamlit client boundary | Placeholder shell |

## Contract principles

- Camera-local components do not assign global identities.
- Re-ID embeddings must record model name and version.
- Storage contracts must preserve camera ID, local track ID, observation time, and source reference.
- API callers do not require direct database access.
- Interfaces should remain testable without model weights or private data.

## Schema boundary

The foundation migration is intentionally empty. Domain tables belong in reviewed feature migrations after their input/output contracts and indexes are agreed.

## Issue ownership rule

Every feature issue should name one primary package from this table, list related packages separately, and state which packages must not be changed. This keeps parallel work isolated and makes review ownership clear.
