# ADR 0002: Use PostgreSQL and pgvector

- Status: Accepted
- Date: 2026-09-21

## Decision

Use PostgreSQL as the centralized metadata store and pgvector as the V1 vector-search backend.

## Rationale

The system combines observations from multiple cameras and needs structured metadata, timestamps, identity relationships, and embedding search in one reviewed persistence boundary.

## Consequences

Database changes require Alembic migrations. FAISS is not part of the foundation default. Vector dimensions and embedding model versions must be explicit in future domain schema design.
