# Software Requirements Specification

## Purpose

The system shall provide an offline-first baseline for associating people observed by multiple fixed cameras using person detection, camera-local tracking, full-body Re-ID embeddings, centralized vector storage, and anonymous global identities.

## V1 functional requirements

- The system shall register camera and source-video metadata.
- The system shall detect people only for the V1 detector scope.
- The system shall track people independently within each camera.
- The system shall generate representative observations from local tracklets.
- The system shall generate and version full-body Re-ID embeddings.
- The system shall store observation metadata and embeddings centrally.
- The system shall retrieve appearance candidates across cameras.
- The system shall assign explainable anonymous global identities.
- The system shall preserve camera and timestamp history for assigned observations.
- The system shall expose backend operations through FastAPI rather than direct worker database access.

## Quality requirements

- V1 processing shall support an arbitrary registered camera count.
- Unit tests shall run without Docker, GPU access, datasets, or model weights.
- Configuration shall separate committed non-secret YAML from local environment secrets.
- Database changes shall be represented by reviewed Alembic migrations.
- Raw data, credentials, model weights, and generated outputs shall remain outside Git.

## Research deliverable

Use SCOUT for evaluation only. Build the full application with frozen CLIP first. Defer adaptation to the final development step using independent training data. Compare frozen CLIP, fine-tuned appearance, time, directed camera adjacency and combined scoring. Support simultaneous views and unseen routes. Show ranked results and explainable journeys on reserved faculty footage. See the [protocol](../../archive/project-history/planning/scout_foundation_and_evaluation.md).

## Explicit exclusions

Quality-aware fusion, pose and motion features, real-time processing, face recognition, named-person identification, LLM search, and production deployment are deferred.

## Open requirements

Exact camera inventory, recording protocol, acceptance thresholds, fusion thresholds, retention duration, and final API resource schemas will be recorded at the corresponding gates in plan 08.
