# Topology-Aware Multi-Camera Person Re-Identification
## Version 1 (V1) Implementation Plan

---

## 1. Purpose and Scope of V1

This document defines the correct Version 1 implementation for the project.

The project is intentionally being developed in multiple versions. This document is strictly for V1 and must not drift into later research layers.

### V1 scope definition

V1 is only:

> A complete, reliable multi-camera Person Re-Identification baseline.

The V1 system must take footage from multiple fixed cameras, detect and track people within each camera independently, generate Re-ID embeddings for observations, perform cross-camera person matching, and maintain a consistent global person identity across all cameras.

V1 must therefore implement the following data flow:

Camera Video(s)
→ Person detection
→ Single-camera tracking
→ Tracklet generation
→ Observation cropping
→ Re-ID embedding extraction
→ Embedding storage/retrieval
→ Cross-camera Re-ID association
→ Global person identity assignment
→ Observation / trajectory history

This is a multi-camera system; it must support N cameras, not just a fixed 3-camera or 4-camera model.

The V1 architecture must allow later addition of topology, quality-aware fusion, and dynamic camera graph logic, but those features are not part of the V1 implementation.

---

## 2. Explicit Non-Goals for V1

The following are deliberately out of scope for V1 and must be documented as future work:

- topology-aware camera transition modeling
- camera graph learning
- topology-constrained association
- quality-aware fusion
- quality estimation for blur / occlusion / motion / visibility
- dynamic graph updates from observed transitions
- advanced spatial-temporal fusion
- GNN-based graph methods
- advanced ReID models beyond baseline engineering comparison
- person parsing / gait / body structure features
- LLM or agentic interface layers
- real-time streaming pipeline
- production-scale deployment architecture

These features may be planned for V2, V3, or later, but they are not V1 requirements.

---

## 3. Core V1 Problem Statement

V1 must solve the problem:

> Given multiple fixed CCTV cameras, video footage from those cameras, known camera IDs, and timestamps, determine whether observations from different cameras correspond to the same person.

This is cross-camera person re-identification, not topology learning, not quality fusion, and not advanced graph reasoning.

A V1 system should be able to answer questions like:

- Does observation A from Camera 1 match observation B from Camera 2?
- Does the same person appear in Camera 3 later in the day?
- Which historical observations belong to the same global identity?

The output should be a global person identity assignment, for example:

Global Identity P001
- Camera 1 → Tracklet T101 → 12:05:10 to 12:05:24
- Camera 2 → Tracklet T203 → 12:07:02 to 12:07:15
- Camera 3 → Tracklet T318 → 12:09:31 to 12:09:48

This must work across an arbitrary number of registered cameras.

---

## 4. Architectural Principle: Independent Camera Workers Feeding a Shared Identity Layer

V1 must be designed as a multi-camera system, not as separate camera-specific pipelines that are isolated from each other.

Conceptually:

Camera 1 ──► Detection ──► Tracking ──► ReID ──┐
Camera 2 ──► Detection ──► Tracking ──► ReID ──┤
Camera 3 ──► Detection ──► Tracking ──► ReID ──┤
Camera N ──► Detection ──► Tracking ──► ReID ──┘
                          │
                          ▼
                 Central Observation Store
                          │
                          ▼
               Cross-Camera ReID Association
                          │
                          ▼
                 Global Person Identity

This means:

- detection and tracking are local to a camera
- ReID feature extraction is applied to local observations
- a centralized observation store aggregates all observations from all cameras
- cross-camera matching is performed centrally using the Re-ID embedding space
- identity linking is done at the global identity layer

This architecture is scalable to N cameras without redesigning the core ReID system.

The implementation does not require separate physical machines for the first version. Multiple camera workers can run on a single machine, but the architecture must be designed as camera-independent and centralized.

---

## 5. V1 Component Classification

Every major component should be clearly classified as one of the following:

| Component | Status |
|---|---|
| Person detection | V1 Required |
| Single-camera tracking | V1 Required |
| Tracklet generation | V1 Required |
| Re-ID embedding extraction | V1 Required |
| Observation storage | V1 Required |
| Embedding retrieval / search | V1 Required |
| Cross-camera Re-ID association | V1 Required |
| Global identity assignment | V1 Required |
| Camera registration / metadata | V1 Required |
| Evaluation pipeline | V1 Required |
| Camera topology learning | Future / V2 |
| Quality-aware fusion | Future / V2+ |
| Dynamic camera graph updates | Future |
| Spatial-temporal fusion | Future |
| GNN or graph-based association | Future |
| Advanced transformer ReID models | Future / optional benchmark |
| LLM or agentic search interface | Future |

This classification is important to prevent scope creep.

---

## 6. Technical Stack Decision for V1

### 6.1 Recommended stack

| Component | Recommended Technology | Notes |
|---|---|---|
| Runtime | Python 3.10+ | Easy for CV, Re-ID, and backend work |
| Containerization | Docker | Standardized environment |
| Detection | YOLO-family model | Use person-only detection |
| Tracking | ByteTrack | Strong within-camera tracking baseline |
| Re-ID model | OSNet as the default baseline | Best fit for a strong V1 baseline |
| Database | PostgreSQL + pgvector | Preferred for multi-camera centralized data storage |
| Vector search | pgvector or optional FAISS abstraction | Keep modular; do not hard-code one vector backend forever |
| Backend API | FastAPI | Lightweight and developer-friendly |
| UI | Streamlit | Useful for demo and debugging |
| Data processing | OpenCV, NumPy, PyTorch | Standard stack |

### 6.2 Storage architecture decision

The previous plan leaned toward SQLite, which is acceptable for small prototypes, but it does not fit the actual V1 multi-camera system design as well as a proper centralized database architecture.

For V1, the preferred design is:

- PostgreSQL for structured data
- pgvector for Re-ID embedding storage and similarity search

This is a better match because multiple independent camera-processing components may generate observations concurrently, and V1 needs a centralized observation layer that can support many camera streams, timestamps, identities, and tracklets.

### 6.3 Why PostgreSQL + pgvector is preferred

- central database is needed for all cameras
- multiple camera workers can insert observations without fragile file-based or local-only storage
- structured metadata is better managed in SQL than in ad hoc JSON files
- row-level identity and association tracking is easier to query and debug
- pgvector supports vector search while keeping the database as the source of truth

### 6.4 FAISS consideration

FAISS is still a valid option if the team wants a specialized vector-search layer or if benchmarking shows better performance. However, it should not be the default architecture unless there is a clear requirement.

The system should be designed with a vector-store abstraction so that:

- pgvector can be used initially
- FAISS can be swapped in later
- storage strategy can change without rewriting the whole pipeline

This keeps the architecture modular and future-proof without overcomplicating V1.

---

## 7. Data Strategy and Dataset Plan

V1 must not treat dataset selection as a single-dataset decision. Different datasets serve different purposes.

### 7.1 Primary final dataset: Own campus dataset

The most important dataset for the final V1 project is the own campus dataset.

It must eventually contain:

- multiple fixed cameras
- known camera IDs
- known identities
- ground-truth person identities across camera transitions
- multiple sessions
- multiple people
- multiple routes across cameras
- different walking speeds
- occlusion and low-visibility scenarios when possible
- different times of day or lighting conditions
- realistic campus CCTV viewpoints

This dataset is necessary because the target domain is not just generic Re-ID; it is campus multi-camera surveillance.

The team must define a recording and labeling protocol that captures:

- person identity labels
- camera ID
- time of entry and exit
- route sequence
- tracklet boundaries
- cross-camera transition ground truth

This is required for proper evaluation of cross-camera matching.

### 7.2 Public dataset 1: MSMT17

MSMT17 should be used as the primary public Re-ID benchmark for:

- baseline model selection
- fine-tuning experiments
- ReID model sanity checks
- fair comparison with standard public results

This is the main public dataset for the Re-ID component.

### 7.3 Public dataset 2: Market-1501

Market-1501 is useful as a supporting benchmark for:

- baseline comparison
- verifying Re-ID feature quality on a standard benchmark
- sanity checks before campus deployment

It is not the main project dataset, but it is useful for standard comparison.

### 7.4 Optional validation dataset: WildTrack

WildTrack can be used for multi-camera validation if needed, especially if the team wants a camera-network-style evaluation beyond a single-view Re-ID benchmark.

It is optional and not a mandatory V1 dependency.

### 7.5 Optional tracking validation: MOT17/MOT20

These datasets may be used to validate the tracking component specifically, but they are not the main Re-ID benchmark for the project.

### 7.6 Datasets to avoid or deprioritize

- CityFlow is not the main project dataset because it is primarily oriented toward vehicle tracking/Re-ID, not general person surveillance under campus conditions.
- Do not add too many datasets just for the sake of it.

The project should clearly state which dataset is used for which purpose.

---

## 8. Model Strategy for V1

### 8.1 Detection model

Use a YOLO-family model for person detection.

The plan should not hard-code one version without validation. The actual selected YOLO version should be based on campus footage performance, speed, and ease of deployment.

Decision principle:

- detect only the person class
- tune confidence thresholds and filtering based on real campus footage
- prefer reliable detections over maximum recall in V1

### 8.2 Tracking model

Use ByteTrack for multi-object tracking within each camera.

Important distinction:

- Tracking is local to a single camera.
- Re-ID is responsible for associating observations across camera boundaries.

Therefore:

- ByteTrack creates local track IDs
- Re-ID decides whether tracks from different cameras correspond to the same person

### 8.3 Re-ID model

Use OSNet as the initial V1 baseline Re-ID architecture.

Reasons:

- strong baseline for person Re-ID
- accessible pretrained models
- manageable training/fine-tuning workload
- good fit for a final-year project demo

The Re-ID layer should be built behind a clean abstraction so that later models can be swapped in without changing the rest of the pipeline.

Later, the team may compare with models like:

- TransReID
- CLIP-ReID
- SOLIDER
- other transformer-based or vision-language Re-ID models

But these are not required for V1 and should remain optional benchmarks or future extensions.

---

## 9. Cross-Camera Association in V1

This is a crucial requirement for V1.

The V1 system must already answer:

> Is person observation A in Camera 1 the same person as observation B in Camera 2?

This is not optional. This is the core objective of the project.

### 9.1 V1 association mechanism

The V1 association mechanism should be based on:

- appearance embedding similarity
- candidate retrieval from a shared embedding store
- basic temporal plausibility checks where useful
- camera-level metadata filtering
- global identity clustering or assignment logic

It must not depend on:

- topology-aware camera graph constraints
- quality-aware fusion
- dynamic graph updates
- advanced spatiotemporal learning

### 9.2 Proposed V1 association flow

For each observation:

1. Extract and normalize embedding
2. Query the embedding database for candidate matches
3. Restrict results by camera and time window if needed
4. Rank candidates using similarity score
5. Apply basic plausibility rules
6. Assign or link a global identity if match confidence is high enough
7. Store the relationship in the identity and observation history tables

This keeps the V1 baseline reliable and explicit without inventing future topology logic.

### 9.3 Future extension point

The cross-camera association module should be designed as a separate abstraction layer so that V2 can insert topology and quality-aware logic later without rewriting the entire system.

For example:

Cross-Camera Association
→ baseline appearance matching (V1)
→ later: quality-aware weighting (V2+)
→ later: topology constraints (V2)
→ later: dynamic graph changes (later)

This is an extension strategy, not a V1 requirement.

---

## 10. V1 Data Flow and Data Model

### 10.1 End-to-end data flow

The V1 pipeline should look like this:

1. Register cameras
2. Load video frames for each camera
3. Run person detection on selected frames
4. Track detections inside each camera
5. Create tracklets for each person within each camera
6. Save representative observations (crops) from tracklets
7. Extract Re-ID embeddings for observations
8. Save observation metadata to a relational database
9. Save embeddings to a vector store
10. Query the vector store for candidate matches across all cameras
11. Resolve cross-camera identity using the baseline association logic
12. Assign global identity labels
13. Store trajectories and identity history
14. Evaluate against ground-truth labels

### 10.2 Core V1 entities

The conceptual database model for V1 should include the following entities:

#### `cameras`
- camera_id
- name
- location
- description
- enabled
- created_at

#### `videos`
- video_id
- camera_id
- file_path
- start_time
- end_time
- fps
- status

#### `processing_sessions`
- session_id
- created_at
- dataset_name
- notes

#### `tracklets`
- tracklet_id
- camera_id
- session_id
- local_track_id
- start_time
- end_time
- source_video_id
- created_at

#### `observations`
- observation_id
- tracklet_id
- camera_id
- session_id
- frame_timestamp
- bbox
- crop_image_path
- embedding_id
- quality_score (optional, but not core V1 logic)
- created_at

#### `embeddings`
- embedding_id
- observation_id
- model_name
- embedding_vector
- embedding_dim
- normalized
- created_at

#### `global_identities`
- identity_id
- label
- created_at
- notes

#### `identity_links`
- link_id
- identity_id
- observation_id
- confidence
- created_at

#### `cross_camera_matches`
- match_id
- observation_a_id
- observation_b_id
- similarity_score
- match_type
- created_at

#### `evaluation_runs`
- run_id
- dataset_name
- config_name
- metrics_json
- created_at

### 10.3 Recommended storage strategy

- PostgreSQL stores the relational metadata and identity graph
- pgvector stores the Re-ID embedding vectors
- image crops are stored on disk or in object storage as needed
- embeddings are linked to observation rows via foreign keys or embedding IDs

This gives the system a coherent source of truth and keeps the vector search layer modular.

---

## 11. Module Responsibilities and Interfaces

V1 should be organized into modules with explicit responsibilities. This helps future extension without turning V1 into a sketch.

### 11.1 Detection module
Responsibilities:

- load video frames
- run person detection
- filter low-confidence detections
- return bounding boxes and timestamps

Interface:

- `detect_frame(frame) -> list[Detection]`
- `detect_video(video_path, camera_id) -> list[Detection]`

### 11.2 Tracking module
Responsibilities:

- assign local person IDs inside one camera
- link detections over time to form tracklets
- manage short interruptions and occlusions

Interface:

- `track(detections, camera_id) -> list[Tracklet]`

### 11.3 Tracklet manager
Responsibilities:

- create tracklet records
- store track boundaries
- select representative observations
- ensure tracklets remain camera-local but globally identifiable later

Interface:

- `build_tracklets(camera_id, detections) -> list[Tracklet]`
- `select_representative_observations(tracklet) -> list[Observation]`

### 11.4 Re-ID feature extraction module
Responsibilities:

- preprocess crops
- run the embedding model
- normalize embeddings
- return vector representation for each observation

Interface:

- `embed_image(image) -> Vector`
- `embed_observation(observation) -> Embedding`

### 11.5 Embedding storage and retrieval module
Responsibilities:

- save embedding to vector store
- query nearest neighbors
- map vector index entries back to observation IDs

Interface:

- `add_embedding(observation_id, embedding)`
- `search(query_embedding, top_k, camera_filter=None, time_filter=None) -> list[MatchCandidate]`

### 11.6 Cross-camera association module
Responsibilities:

- accept candidate matches from the embedding search
- apply baseline appearance matching logic
- assign global identity or create a new identity
- store match relationships

Interface:

- `associate_observation(observation) -> identity_id`
- `resolve_candidates(observation, candidates) -> decision`

### 11.7 Identity management module
Responsibilities:

- maintain global identity set
- merge or link observations into identities
- keep identity history consistent

### 11.8 Evaluation module
Responsibilities:

- validate detections, tracking, and Re-ID matching against ground truth
- compute Rank-1, Rank-5, mAP, identity consistency, and association metrics

---

## 12. Implementation Sequence in Dependency Order

The implementation should follow a disciplined order. The dependency flow matters more than raw speed.

### Phase 0: Requirements Freeze and Scope Lock

Tasks:

- finalize V1 scope
- confirm excluded features
- define exact project objective and success conditions
- align the team on the avoided future features

Deliverables:

- V1 scope document
- version boundary definition
- explicit future-work list

### Phase 1: Project Foundation and Dataset Preparation

Tasks:

- initialize repository
- configure Docker
- set up Python environment
- define dataset folder structure
- collect and organize campus dataset and public benchmark data

Deliverables:

- working dev environment
- dataset folders and labeling protocol
- camera metadata register

### Phase 2: Camera Metadata and Video Ingestion

Tasks:

- define camera IDs
- insert cameras into the database
- create data loading utilities
- ensure each recorded video is mapped to a camera and session

Deliverables:

- camera registry
- video ingestion pipeline

### Phase 3: Detection Pipeline

Tasks:

- integrate YOLO
- process frames from all cameras
- filter out invalid detections
- export detection metadata for debugging and evaluation

Deliverables:

- robust per-frame detection output
- clear detection validation pipeline

### Phase 4: Tracking and Tracklet Generation

Tasks:

- integrate ByteTrack
- assign local track IDs per camera
- create tracklets over time
- store tracklet records in the database

Deliverables:

- reliable within-camera tracklets
- local track IDs stored and queryable

### Phase 5: Observation Cropping and Metadata Creation

Tasks:

- select representative observations from each tracklet
- save crop images
- store crop metadata and bounding boxes

Deliverables:

- observation records with crop paths
- crop dataset ready for Re-ID

### Phase 6: Re-ID Feature Extraction

Tasks:

- load pretrained OSNet model
- preprocess crop images
- normalize embeddings
- store embeddings and metadata

Deliverables:

- embedding generation pipeline
- vector representation for every observation

### Phase 7: Embedding Storage and Candidate Search

Tasks:

- save embeddings to vector store
- implement nearest-neighbor retrieval
- map vector ids back to observation IDs
- support camera/time filtering at query time

Deliverables:

- working embedding search service
- query-to-candidate retrieval flow

### Phase 8: Cross-Camera Association and Identity Assignment

Tasks:

- implement baseline association logic
- link candidate matches to global identity
- assign new identities when necessary
- maintain identity history

Deliverables:

- cross-camera identity decisions
- identity assignment results

### Phase 9: Evaluation and Benchmarking

Tasks:

- evaluate detection quality
- evaluate tracking quality
- evaluate Re-ID performance on MSMT17 / Market-1501
- evaluate end-to-end identity performance on campus data

Deliverables:

- evaluation metrics report
- error analysis summary
- V1 performance benchmark

### Phase 10: Freeze and Documentation

Tasks:

- finalize core V1 pipeline
- document module interfaces
- document data flow and schema
- write training/inference instructions
- present demo-ready results

Deliverables:

- stable V1 baseline
- project documentation
- final V1 artifact set

---

## 13. Evaluation Methodology

V1 must be measurable. The evaluation should be explicit and should compare the system against a real baseline.

### 13.1 Detection metrics

Use standard object detection metrics such as:

- precision
- recall
- AP / mAP where relevant
- detection confidence quality

### 13.2 Tracking metrics

Use tracking metrics such as:

- IDF1
- MOTA
- MOTP
- fragmentation rate
- track continuity

Tracking quality is important because broken tracklets negatively affect Re-ID and identity consistency.

### 13.3 Re-ID metrics

Use standard Re-ID evaluation metrics:

- Rank-1 accuracy
- Rank-5 accuracy
- mAP

The Re-ID model should be evaluated on:

- MSMT17
- Market-1501
- campus validation data

### 13.4 Cross-camera association metrics

Measure the actual V1 objective:

- correct associations across camera pairs
- false matches
- missed associations
- identity switch rate
- identity consistency across time
- observation-to-identity correctness

### 13.5 End-to-end V1 validation

The most important evaluation is not just ranking accuracy; it is whether a known person can be correctly identified across the camera network.

Example acceptance test:

- take one query observation from Camera A
- check whether the system retrieves observations of the same person from Camera B, C, and D
- confirm identity consistency across those observations

This is the actual V1 success criterion.

---

## 14. Versioned Research Architecture

The following should be explicitly stated in the project plan to prevent scope drift.

### V1: Multi-Camera Person Re-ID Baseline

- Detection
- Tracking
- Tracklets
- Re-ID features
- Cross-camera matching
- Global identity tracking
- Observation history

### V2: Topology-Aware Person Re-ID

V1 +
- camera topology modeling
- transition/reachability constraints
- topology-aware candidate filtering

### V3: Quality-Aware and Context-Aware Fusion

V2 +
- quality estimation
- quality-aware scoring
- uncertainty-aware association decisions

### Later: Dynamic Graph and Advanced Models

- dynamic graph updates from observations
- more advanced spatiotemporal fusion
- graph-based matching methods
- additional advanced research layers

This makes the project path clear and prevents V1 from being overengineered.

---

## 15. Technical Risks and Mitigation Strategies

### Risk 1: Weak detection quality on campus footage
Mitigation:

- tune selection using real CCTV footage
- validate detector on campus data before finalizing the pipeline
- prefer robust detection over aggressive false positives

### Risk 2: Track fragmentation across occlusions
Mitigation:

- configure ByteTrack with suitable overlap and re-identification behavior
- keep tracklet continuity logic simple and reliable
- add evaluation on track fragmentation for V1

### Risk 3: Re-ID model poor generalization across cameras
Mitigation:

- evaluate on MSMT17 and Market-1501 first
- test on campus dataset before finalizing model choice
- use a strong baseline such as OSNet

### Risk 4: Storage architecture mismatch with multi-camera operations
Mitigation:

- use PostgreSQL as the main structured store
- keep vector backend modular
- do not hard-code a single vector backend without flexibility

### Risk 5: Cross-camera matching produces false associations
Mitigation:

- maintain clear identity assignment logic
- restrict to basic temporal and camera rules in V1
- do not hide uncertainty in the V1 layer

### Risk 6: Scope creep into future research features
Mitigation:

- maintain a strict V1 scope definition
- classify components as V1 required vs future
- keep advanced features out of the V1 demo unless they are required for the baseline

---

## 16. Open Decisions That Need Experimental Validation

Some decisions are not settled by theory alone and should be explicitly tested:

- exact detection confidence thresholds for campus footage
- optimal sampling strategy for representative observations per tracklet
- whether candidate retrieval is sufficient without topology in V1
- best vector database strategy for the actual dataset size
- best level of temporal filtering to apply without harming valid matches
- whether OSNet is sufficient as the initial V1 baseline or whether another baseline is more stable

These are not arguments for adding future features. They are experimental decisions to be resolved during V1 implementation.

---

## 17. Final V1 Design Summary

V1 is a multi-camera person re-identification pipeline that performs the following functions:

- registers cameras
- ingests video
- detects people per camera
- tracks them within each camera
- creates tracklets
- extracts appearance embeddings
- indexes and retrieves embeddings globally
- matches observations across cameras using appearance and basic validity checks
- assigns global identities to related observations
- stores the results for evaluation and later extension

This is the correct V1 baseline.

It is not a topology system.
It is not a quality-aware fusion system.
It is not a dynamic graph system.
It is not a full research stack.

It is a complete and reliable multi-camera person re-identification system that provides a strong foundation for V2 and beyond.

---

## 18. GitHub Roadmap Section

## Project Roadmap

### Milestone 1: Project Setup and Scope Freeze
- [ ] Finalize V1 objective and non-goals
- [ ] Confirm V1 requirements and excluded future features
- [ ] Set up repository structure and development environment
- [ ] Configure Docker, Python environment, and dependency management
- [ ] Create dataset folder structure and labeling protocol

### Milestone 2: Dataset and Camera Foundation
- [ ] Define camera registry schema
- [ ] Register all camera IDs and metadata
- [ ] Prepare public dataset access (MSMT17, Market-1501)
- [ ] Prepare campus dataset recording and labeling workflow
- [ ] Build video ingestion support for multiple camera feeds

### Milestone 3: Detection and Tracking Pipeline
- [ ] Integrate YOLO detector for person-only detection
- [ ] Tune detection thresholds for campus footage
- [ ] Integrate ByteTrack for single-camera tracking
- [ ] Validate detection/tracking output on sample video clips
- [ ] Store tracklet metadata in the database

### Milestone 4: Observation Generation and Re-ID Input Preparation
- [ ] Create observation extraction from tracklets
- [ ] Save representative crop images for each tracklet
- [ ] Link crops to camera and timestamp metadata
- [ ] Validate crop quality and consistency
- [ ] Prepare observation dataset for embedding generation

### Milestone 5: Re-ID Feature Extraction and Storage
- [ ] Load pretrained OSNet baseline model
- [ ] Implement preprocessing and embedding extraction pipeline
- [ ] Normalize embeddings for similarity scoring
- [ ] Store observation metadata in PostgreSQL
- [ ] Store embeddings in pgvector or modular vector backend

### Milestone 6: Cross-Camera Matching and Identity Assignment
- [ ] Implement candidate retrieval for observation queries
- [ ] Build baseline appearance-based cross-camera matching logic
- [ ] Apply basic temporal / camera plausibility rules
- [ ] Build global identity assignment layer
- [ ] Validate identity linking across multiple cameras

### Milestone 7: API and Demo Interface
- [ ] Build FastAPI service for ingestion and query endpoints
- [ ] Expose search and match retrieval routes
- [ ] Build Streamlit demo UI for image-based query
- [ ] Display matched observations with metadata and scores
- [ ] Validate end-to-end workflow in a demo session

### Milestone 8: Evaluation and Benchmarking
- [ ] Evaluate detector on test data
- [ ] Evaluate tracker on controlled sequences
- [ ] Evaluate Re-ID on MSMT17 and Market-1501
- [ ] Evaluate end-to-end identity matching on campus data
- [ ] Compute Rank-1, Rank-5, mAP, and identity consistency metrics

### Milestone 9: V1 Freeze and Documentation
- [ ] Lock the final V1 architecture and implementation scope
- [ ] Document module interfaces and operational flow
- [ ] Produce final evaluation report
- [ ] Prepare V1 demo and presentation material
- [ ] Document future V2 features and extension points

---

## 19. Next Immediate Actions

1. Freeze the V1 scope and confirm that topology, quality fusion, and dynamic graph learning are future work.
2. Finalize the research and campus dataset strategy.
3. Set up the PostgreSQL + pgvector foundation and the camera metadata schema.
4. Implement detection and tracking on a single representative camera first.
5. Build the observation generation and embedding pipeline.
6. Add the centralized cross-camera association layer.
7. Evaluate the baseline and freeze the V1 version.

This is the correct and technically coherent V1 implementation plan for the project.
