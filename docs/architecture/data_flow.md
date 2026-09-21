# Data Flow

## Status

The flow below is the approved V1 target flow. Only the configuration, service shell, and health path are implemented in the current repository. The perception, embedding, association, and identity steps are planned implementation work.

## Processing flow

1. A recorded video is registered with a camera identifier and source-time metadata.
2. A camera-local detector produces person bounding boxes.
3. A camera-local tracker groups detections into local tracklets.
4. Representative observations are selected from each tracklet.
5. The Re-ID worker generates full-body embeddings for selected observations.
6. The worker sends observation metadata and embeddings through the FastAPI boundary.
7. PostgreSQL stores metadata and pgvector stores the embedding representation.
8. The association layer retrieves appearance candidates across cameras.
9. The identity layer assigns or updates an anonymous global identity.
10. Evaluation compares assignments with held-out ground truth.

## Data ownership

Workers communicate with the backend rather than writing directly to PostgreSQL. The backend and reviewed storage layer own database access. Raw video and model weights remain local inputs and are not database migration assets.

## Future extensions

Topology-constrained candidate search, quality weighting, temporal plausibility, motion consistency, and topology updates can be added after the baseline contracts are stable. These extensions must not silently change V1 evaluation semantics.
