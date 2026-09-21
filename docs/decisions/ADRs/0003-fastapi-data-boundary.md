# ADR 0003: Use FastAPI as the Data Boundary

- Status: Accepted
- Date: 2026-09-21

## Decision

Workers communicate with FastAPI rather than accessing PostgreSQL directly.

## Rationale

A single application boundary keeps storage access, validation, authorization, and future API evolution centralized while allowing workers to remain replaceable.

## Consequences

Worker and UI interfaces must use documented API contracts. The Streamlit client must not become a second database client. Internal storage code remains behind the API and repository boundaries.
