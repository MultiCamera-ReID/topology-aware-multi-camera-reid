# Topology-Aware Multi-Camera Person Re-Identification

## Current product review and revision

- [Current Product Review](CURRENT_PRODUCT_REVIEW.md)
- [Project V2 product revision log](EDIT.md)

A final-year research and engineering project focused on building a practical multi-camera person Re-Identification system for campus surveillance settings.

The goal is to detect and track people across multiple camera views, generate appearance embeddings, and link observations belonging to the same person across different cameras using a centralized cross-camera Re-ID framework.

This project is structured in progressive versions: V1 delivers the core multi-camera Re-ID baseline, while later versions extend the system with topology-aware association, quality-aware fusion, and dynamic camera-graph reasoning.

## Project Status

🚧 In active development

## Documentation Index

- [Git & GitHub Development Workflow](./GIT_GITHUB_WORKFLOW.md)
- [V1 Implementation Plan](../planning/v1_implementation_plan.md)
- [Project Blueprint](../architecture/reid_project_blueprint.md)

- Current focus: V1 multi-camera person Re-ID baseline
- Version target: stable end-to-end baseline for cross-camera identity association
- Research direction: topology-aware, quality-aware, and spatiotemporal extension in later versions

## V1 Project Objective

Version 1 is intentionally restricted to a complete and reliable multi-camera person Re-ID pipeline.

V1 must do the following:

- ingest footage from multiple fixed cameras
- detect people in each camera stream
- track people within each camera independently
- generate tracklets and representative person observations
- extract Re-ID embeddings for each observation
- store observations and embeddings in a centralized database
- match observations across cameras using a baseline cross-camera Re-ID mechanism
- assign consistent global person identities across the camera network

This is the core baseline on which later topology and quality-aware layers will be built.

## What is not in V1

The following are explicitly planned for future versions and are not part of V1 scope:

- camera topology learning
- topology-constrained association
- quality-aware fusion
- dynamic camera graph updates
- advanced graph-based association methods
- LLM or agentic workflow layers
- real-time streaming pipeline
- advanced research extensions beyond the baseline Re-ID system

## High-Level Architecture

```text
Camera 1 ──► Detection ──► Tracking ──► ReID ──┐
Camera 2 ──► Detection ──► Tracking ──► ReID ──┤
Camera 3 ──► Detection ──► Tracking ──► ReID ──┤
Camera N ──► Detection ──► Tracking ──► ReID ──┘
                          │
                          ▼
                 Central Observation Store
                          │
                          ▼
               Cross-Camera Re-ID Association
                          │
                          ▼
                 Global Person Identity
```

## Core Technical Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.10+ |
| Detection | YOLO family |
| Tracking | ByteTrack |
| Re-ID Model | OSNet baseline |
| Storage | PostgreSQL + pgvector |
| Backend API | FastAPI |
| UI / Demo | Streamlit |
| Data Processing | OpenCV, NumPy, PyTorch |
| Containerization | Docker |

## Key Project Principles

- V1 is a multi-camera Re-ID baseline, not a topology research system
- tracking and Re-ID are separate responsibilities
- Re-ID association is performed centrally across camera observations
- the architecture must support N cameras without redesign
- the pipeline is designed for future addition of topology and quality-aware layers

## Versioned Research Roadmap

### V1 — Multi-Camera Person Re-ID Baseline
- detection
- tracking
- tracklets
- observation extraction
- Re-ID embeddings
- cross-camera identity matching
- global identity assignment

### V2 — Topology-Aware Person Re-ID
- camera topology learning
- transition-aware candidate filtering
- spatial and temporal constraints

### V3 — Quality-Aware and Context-Aware Fusion
- quality estimation
- quality-weighted matching
- uncertainty-aware decision making

### Later — Dynamic Graph and Advanced Research Extensions
- dynamic camera graph updates
- richer spatiotemporal modeling
- advanced Re-ID model comparison and research extensions

## GitHub Project Workflow

This project should be managed professionally using GitHub features to keep the work structured and collaborative.

### Recommended GitHub workflow

- Use GitHub Issues for feature work, bugs, and research tasks
- Use GitHub Milestones for each major deliverable and version phase
- Use GitHub Projects for Kanban-style tracking
- Use labels such as: `v1`, `v2`, `research`, `model`, `dataset`, `backend`, `frontend`, `bug`, `blocker`, `documentation`
- Use Pull Requests for every meaningful change
- Use Discussions for design decisions and experiment notes
- Keep branch naming consistent, e.g.:
  - `feature/detection-pipeline`
  - `feature/bytetrack-integration`
  - `feature/reid-embedding-store`
  - `feature/cross-camera-matching`
  - `docs/v1-implementation-plan`

## Repository Structure

```text
project/
├── docs/
│   ├── planning/v1_implementation_plan.md
│   └── architecture/reid_project_blueprint.md
├── README.md
├── .gitignore
├── requirements.txt
├── docker/
│   └── Dockerfile
├── data/
│   ├── videos/
│   ├── crops/
│   └── metadata/
├── app/
│   ├── detection/
│   ├── tracking/
│   ├── reid/
│   ├── db/
│   ├── api/
│   ├── ui/
│   └── utils/
├── scripts/
├── tests/
└── notebooks/
```

## Milestone Summary for GitHub

### Milestone 1: Scope Freeze and Environment Setup
- [ ] Finalize V1 objective and non-goals
- [ ] Confirm excluded future features
- [ ] Set up repository and GitHub project structure
- [ ] Configure Docker and Python environment
- [ ] Prepare dataset directory structure and labeling workflow

### Milestone 2: Camera and Dataset Foundation
- [ ] Define camera registry schema
- [ ] Register all camera IDs and metadata
- [ ] Prepare public dataset access (MSMT17, Market-1501)
- [ ] Prepare campus dataset recording and annotation protocol
- [ ] Build multi-camera video ingestion support

### Milestone 3: Detection and Tracking Pipeline
- [ ] Integrate YOLO for person-only detection
- [ ] Tune detection thresholds for campus footage
- [ ] Integrate ByteTrack for within-camera tracking
- [ ] Validate detection and tracking output on sample clips
- [ ] Store tracklet metadata in the database

### Milestone 4: Observation Generation and Re-ID Inputs
- [ ] Extract person crops from tracklets
- [ ] Save representative observation images
- [ ] Link observations to camera and timestamp metadata
- [ ] Validate crop consistency and quality
- [ ] Prepare dataset for embedding generation

### Milestone 5: Re-ID Embedding Pipeline
- [ ] Load pretrained OSNet baseline model
- [ ] Implement preprocessing and embedding extraction
- [ ] Normalize embedding vectors
- [ ] Store observation metadata in PostgreSQL
- [ ] Store embeddings in pgvector or abstracted vector store

### Milestone 6: Cross-Camera Matching and Identity Assignment
- [ ] Implement candidate retrieval across all cameras
- [ ] Build baseline appearance-based cross-camera matching logic
- [ ] Apply basic temporal and camera plausibility checks
- [ ] Generate global identity assignments
- [ ] Validate identity linking across multiple cameras

### Milestone 7: Backend and Demo Interface
- [ ] Build FastAPI endpoints for indexing and search
- [ ] Expose camera, tracklet, and observation APIs
- [ ] Implement image-based query flow
- [ ] Build Streamlit demo interface
- [ ] Show ranked cross-camera match results with metadata

### Milestone 8: Evaluation and Benchmarking
- [ ] Evaluate detection performance on validation data
- [ ] Evaluate tracking continuity and fragmentation
- [ ] Evaluate Re-ID on MSMT17 and Market-1501
- [ ] Evaluate end-to-end identity matching on campus data
- [ ] Compute Rank-1, Rank-5, mAP, and identity consistency metrics

### Milestone 9: V1 Freeze and Documentation
- [ ] Freeze the final V1 architecture and implementation scope
- [ ] Validate end-to-end demo functionality
- [ ] Document module boundaries and interfaces
- [ ] Publish final V1 evaluation report
- [ ] Record future V2 and V3 extension points

## Evaluation Focus for V1

The V1 system will be judged by whether it can correctly answer the following:

> Given a person observation in one camera, can the system identify the same person in other camera views and assign a consistent global identity?

Core evaluation metrics:

- detection quality
- tracking effectiveness
- Re-ID Rank-1 and Rank-5 accuracy
- mAP
- cross-camera association accuracy
- identity consistency across the camera network

## Documentation

Project documentation and design notes are maintained in the docs directory, including:

- implementation plan
- project blueprint
- architecture notes
- dataset strategy
- research milestone records

## Team

Final-year project — B.Tech Artificial Intelligence & Data Science
Rajagiri School of Engineering and Technology

## Repository Goals

This repository is intended to serve as a professional, structured, and research-driven project workspace for building the V1 multi-camera Re-ID system and preparing the foundation for future topology-aware and quality-aware extensions.
