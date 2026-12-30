# Phase 7 · Storage, API and execution

**Gate 7 passed locally.** [Start or resume a run](../../../docs/guides/local_execution_and_api.md). The isolated scout7 Compose project exposes [Streamlit](http://127.0.0.1:8577) and [FastAPI](http://127.0.0.1:8077/docs) on loopback. The dashboard is an operations and inspection interface. Synchronized replay and the faculty workflow remain Phase 8.

## Implementation

- Alembic has one head, 0002_phase7. The immutable legacy_run_schema module defines 12 domain tables. Migrations enable pgvector and leave the extension installed on downgrade. Run-local foreign keys bind cameras, tracks, observations, membership, decisions, links and embeddings to their run. Model and graph definitions are shared by version. Each track stores one non-null identity.
- Each run stores one association result for retrieval. The selected result is the original Phase 6 combined method. Alternative scores are retained in the decision records. The Phase 6.1 experiment remains separate.
- The API resolves fixed artifact locations and checks source registration, file hashes, model metadata, chronology, track membership, crops and vectors. It writes the materialized journeys, raw observations, accepted links, decisions and evaluation summaries in one PostgreSQL transaction using COPY. Reads of incomplete runs return a conflict. Crop files and source videos stay outside PostgreSQL.
- The native worker uses a renewable lease and persists progress through the API. It invokes the Phase 5.2 pipeline, Phase 6 association, verification and evaluation in their dedicated environments. A generated video without detections completes with an empty gallery. Uncalibrated video uses appearance fallback and no SCOUT geometry.
- Exact pgvector cosine search excludes the query camera and honors additional exclusions. There is no approximate index. This keeps retrieval exact for the current gallery size. Pagination bounds large queries. The UI reads only from the API.

## Local validation evidence

| Run | Frames | Tracks | Vectors | Groups | Decisions |
|---|---:|---:|---:|---:|---:|
| Saved SCOUT validation | 14,400 | 1,939 | 1,308 | 1,763 | 736,552 |
| Fresh SCOUT cameras 1 and 2 | 40 | 17 | 16 | 13 | 63 |
| Generated blank AVI | 4 | 0 | 0 | 0 | 0 |

The full run was imported from the verified Phase 5.2 and Phase 6 artifacts. A fresh two-camera job processed validation frames 8400–8419. Interrupting the client immediately after tracking produced a failed first attempt. Attempt two reused tracking and completed association and evaluation. The worker also processed an unlabelled generated AVI from a registered filename. Reusing the saved registration key returned the completed run without duplicating results.

- Started on a new pgvector PostgreSQL 16 volume, migrated to head and ran Alembic schema comparison. The existing scout-main database was left alone.
- Rebuilt the API and UI images, checked all three Compose health checks and used Chrome to inspect the full run, search matches, history and crop display. The Streamlit application test exercised all three runs. A NumPy 1.26 incompatibility with PyArrow 26 was reproduced and fixed by pinning PyArrow 19.0.1 in the main environment.
- Compared ordered top-ten hits for three full-gallery queries with exact NumPy cosine ranking after excluding the source camera. All 30 positions matched. The database integration fixture independently checks scores, invalid dimensions, incompatible models, camera filters, empty results, rollback, duplicate submissions and run isolation.
- Restarted PostgreSQL and FastAPI. Retrieved the same run histories and repeated the ranking checks. Restored a custom-format dump to phase7_restore. All 12 table counts, run statuses, checkpoints, identity payload hashes and vector hashes matched. The three runs contained 161,551 tracked observations, 1,324 vectors, 736,615 decisions and 180 accepted links. This verifies the database snapshot only. Back up artifacts separately.
- Local main suite with database enabled passed 60 tests with three environment-specific skips. The worker suite passed seven tests including generated video. The evaluation suite passed three. Starlette emitted a non-failing TestClient deprecation warning for httpx. The GitHub workflow adds CPU tests, migrations, database checks and restore verification. Remote CI has not run here.

## Outstanding work

Keep [accuracy improvement](identity_accuracy_analysis.md) independent. The full baseline assignment F1 remains 15.04%. Storage and API validation do not improve tracking accuracy. No model training or reserved evaluation took place. The local service assumes trusted users and a shared artifact filesystem. Run native workers explicitly. Recovery restarts an incomplete stage, so an interrupted detection stage will repeat its computation.
