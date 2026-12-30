# 03 — Technology Stack and Architecture (V1)

Status: **Proposed for team sign-off**
Scope: Multi-camera person Re-ID pipeline, V1 only.

---

## 1. Final Stack Decision

| Layer | Decision | Version / Notes |
|---|---|---|
| Runtime language | Python | 3.10+ |
| Containerization | Docker | phased rollout — see Section 6 |
| Detection | YOLO-family (e.g. YOLOv8/v11) | person class only, per-camera worker |
| Within-camera tracking | ByteTrack | associates detections into tracklets per camera |
| Re-ID model | OSNet (primary baseline) + CLIP (comparison option) | see Section 5 for rationale and phasing |
| Centralized store | PostgreSQL + pgvector | one schema for cameras, tracklets, observations, embeddings, global identities |
| Vector search | pgvector (ANN index: IVFFlat or HNSW) | keeps embeddings and metadata in one system — no separate vector DB in V1 |
| Backend API | FastAPI | ingestion endpoints, query/match endpoints, identity resolution endpoints |
| UI / demo | Streamlit | **deferred** — built last, after pipeline is validated (see Section 6) |
| Core processing | OpenCV, NumPy, PyTorch | shared across all workers |

**Flag for the team:** OSNet-as-baseline is a simplification from the earlier CLIP/SCHP/CoOp + FAISS direction. If the faculty guide's "must contribute at algorithm/system level" constraint still applies, treat OSNet as the *pipeline-validation* baseline, and decide explicitly where the real contribution sits — likely the CLIP fine-tuning/CoOp work or the cross-camera matching layer, not the embedding model itself.

---

## 2. Architecture

```
Camera 1 ──► Detection (YOLO) ──► Tracking (ByteTrack) ──► ReID (OSNet) ──┐
Camera 2 ──► Detection (YOLO) ──► Tracking (ByteTrack) ──► ReID (OSNet) ──┤
Camera 3 ──► Detection (YOLO) ──► Tracking (ByteTrack) ──► ReID (OSNet) ──┤
Camera N ──► Detection (YOLO) ──► Tracking (ByteTrack) ──► ReID (OSNet) ──┘
                                        │
                                        ▼
                     Central Observation Store (PostgreSQL + pgvector)
                     (tracklets, representative crops, embeddings, metadata)
                                        │
                                        ▼
                     Cross-Camera Re-ID Association (pgvector ANN search
                     + matching/thresholding logic, exposed via FastAPI)
                                        │
                                        ▼
                          Global Person Identity
                     (identity table, camera-sighting history)
                                        │
                                        ▼
                Streamlit Demo / UI  ← built LAST, once pipeline is proven
                (live camera feed, tracklet browser, identity viewer)
```

### Component responsibilities (V1)

| Component | Responsibility | Talks to |
|---|---|---|
| Camera worker (per camera) | Reads stream, runs YOLO detection, runs ByteTrack, buffers per-camera tracklets, picks representative crop(s) per tracklet, runs Re-ID model to get embedding | Writes to Postgres via FastAPI ingestion endpoint (or direct DB write — open question) |
| Central Observation Store | Persists cameras, tracklets, observations, embeddings (pgvector column), timestamps | Read/written by workers and by the matching service |
| Cross-Camera Association service | Runs ANN search over pgvector for each new observation, applies a similarity threshold, creates/updates global identity links | Reads/writes Postgres, exposed through FastAPI |
| FastAPI backend | Ingestion endpoints, query endpoints (get identity history, get tracklets for a camera, trigger matching), auth/health | Postgres, camera workers, Streamlit (once built) |
| Streamlit UI | Visualizes camera feeds, tracklets, cross-camera identity timeline, lets a user inspect matches | FastAPI only — **not started until pipeline validated** |
| Docker | Packages each service so the whole pipeline runs identically on any machine | N/A — see phased rollout below |

---

## 3. V1-required vs. Future Work

| Feature | V1 | Future (V2+) |
|---|---|---|
| Per-camera detection (YOLO) | ✅ | — |
| Within-camera tracking (ByteTrack) | ✅ | — |
| Baseline Re-ID (OSNet) | ✅ | Swap in cloth-change-robust / stronger backbone |
| CLIP-based Re-ID (comparison) | ✅ optional, as a second embedding path for comparison | Fine-tuned CLIP + CoOp prompts as the real contribution |
| Centralized storage (Postgres + pgvector) | ✅ | Possibly a dedicated vector DB (FAISS/Milvus) if scale demands it |
| Cross-camera matching (embedding similarity + threshold) | ✅ Baseline only | Spatial-temporal fusion, causal identity matching, camera-topology modeling |
| Global identity assignment | ✅ Baseline (greedy/threshold-based) | Graph-based / probabilistic identity resolution |
| UI / demo (Streamlit) | ✅ but built last, after pipeline validated with logs/visual debug output | Polish, live video smoothness |
| Camera network topology awareness | ❌ Out of scope | ✅ V2 |
| Quality-aware matching (occlusion, blur, pose handling) | ❌ Out of scope | ✅ V2 |
| Long-term cloth-change robustness (full CC-ReID backbone) | ❌ Out of scope for V1 baseline | ✅ V2 — likely home for earlier CC-ReID seminar work |
| Edge/distributed deployment | ❌ Out of scope | ✅ Possible V2 direction |

---

## 4. Re-ID Model Options — Demo Feasibility

Judged specifically on "can we get a believable, working demo running without weeks of extra setup":

| Option | Demo feasibility | Notes |
|---|---|---|
| **OSNet** | ✅ Easiest | Pretrained weights via `torchreid` (Market1501/DukeMTMC/MSMT17), pip-installable, real-time capable even on modest hardware. Use this to prove the pipeline works end-to-end first. |
| **CLIP (off-the-shelf)** | ✅ Demoable now | `open_clip`/`transformers`, no training needed to extract embeddings and run cosine similarity. Expect weaker matching accuracy than OSNet since CLIP isn't purpose-built for fine-grained person Re-ID — good as a labeled "baseline CLIP" comparison, not as the sole demo. |
| **CLIP + CoOp fine-tuning** | ⚠️ Real project work | Requires an actual training loop on a Re-ID/CC-ReID dataset — not plug-and-play. This is where the "novel contribution" narrative likely belongs. |
| **CC-ReID-specific backbones** (CAL, AIM, etc.) | ⚠️ Hardest | Few pip-installable checkpoints; usually requires cloning research repos and matching their exact dataset preprocessing (PRCC/LTCC/VC-Clothes). Good for an "implemented from CC-ReID literature" story, not a quick demo. |
| **TransReID** | ⚠️ Middling | Official repo + pretrained weights exist, but heavier (ViT backbone), slower inference, more GPU memory. |

**Recommended sequencing:** OSNet first to validate the full pipeline → add CLIP (off-the-shelf) as a second embedding path behind a flag for comparison → fine-tune CLIP/CoOp or bring in a CC-ReID backbone as the later, more "contribution-worthy" work.

---

## 5. Docker — Phased Rollout

Docker doesn't need to wait for a finished pipeline, but forcing everything into containers immediately (before models are chosen/tuned) slows iteration. Phased plan:

1. **Now:** Containerize the **database** (official `pgvector/pgvector` image) and a **skeleton FastAPI service**. Low risk, immediate payoff — gives the team a shared schema and shared dev environment before any model code diverges.
2. **During model development:** Let camera workers (YOLO / ByteTrack / Re-ID) run **natively or in notebooks** for fast iteration. GPU passthrough in Docker adds real friction (especially on Windows/WSL2) and isn't worth it while models are still being tuned.
3. **Once the worker pipeline is stable:** Containerize the camera worker too, so the full flow (camera → detection → tracking → Re-ID → DB → matching) runs via a single `docker-compose up`.
4. **Last:** Add Streamlit as its own container, once there's something worth demoing.

This keeps Docker's benefits (consistency, easy onboarding, deployable demo) without slowing down the model-tuning phase where flexibility matters most.

---

## 6. UI — Deferred by Design

No UI is needed to validate the pipeline. Detect → track → embed → match → global-ID can be verified with:
- log/print statements,
- saved crops + embeddings inspected in a notebook,
- simple OpenCV/matplotlib debug output (boxes + IDs drawn on frames, saved as images/video).

Streamlit is built **only once the pipeline works end-to-end and there's something real to demo** — building it earlier means rebuilding it as pipeline internals change.

---

## 7. Acceptance Criteria Tracking

- [x] Final stack decision recorded (Section 1)
- [x] Architecture diagram created (Section 2)
- [x] Major components mapped to V1 responsibilities (Section 2 table)
- [x] V1-required vs. future work agreed (Section 3)
- [x] Re-ID model options and demo feasibility documented (Section 4)
- [x] Docker and UI sequencing agreed (Sections 5–6)
- [ ] Team sign-off obtained — **pending**: circulate this doc and get explicit agreement from all teammates + faculty guide before implementation starts.

---

## 8. Open Questions for Team Discussion

1. Do camera workers write to Postgres directly, or always go through the FastAPI ingestion endpoint?
2. What similarity threshold / matching rule counts as a "baseline" cross-camera match for V1 — fixed cosine threshold, top-k with manual review, or something else?
3. Does the faculty guide's "no wrapping existing models" constraint need a stated mitigation now, or can it be deferred to the V2/contribution proposal?
4. Is FAISS worth keeping alongside Postgres (matching the earlier-cited base paper) instead of relying solely on pgvector, given the added sync complexity?
5. Timeline: at what point does the team consider the OSNet pipeline "validated enough" to start the CLIP fine-tuning / CoOp work in parallel?
