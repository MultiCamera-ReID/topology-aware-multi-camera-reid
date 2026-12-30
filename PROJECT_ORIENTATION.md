# Project Orientation and Resume Guide

This guide is for returning to the project after time away. It summarizes the intended system, what the repository contains, where development stands, and a practical way to resume work.

## In one minute

This is a research project for matching the same anonymous person across multiple fixed cameras. Each camera is processed independently to detect people and build local tracklets. The system chooses useful frames from each tracklet, extracts appearance embeddings, stores them, then associates likely matches across cameras and displays their history.

The project name says **topology-aware**, but the current baseline does not yet use a camera topology graph. The current documented V1 approach relies on appearance similarity and basic temporal filtering. Topology-aware reasoning is intended future research work.

The end goal is to measure whether camera relationships and timing constraints improve cross-camera identity association over the V1 appearance baseline, using annotated multi-camera data and reproducible evaluation. Keep identities anonymous. This is person re-identification, not named-person or face recognition.

## What the pipeline does

```text
Recorded camera videos
  -> person detection (YOLOv8)
  -> independent camera-local tracking (ByteTrack)
  -> tracklets and representative observations/crops
  -> full-body appearance embeddings (OSNet)
  -> PostgreSQL + pgvector storage and similarity search
  -> cross-camera association into anonymous global identities
  -> evaluation and a Streamlit result viewer
```

A local track ID only identifies a track within one camera. Cross-camera association creates a separate global identity. V1 is offline and batch-oriented. Real-time streaming, learned camera topology, quality-aware embedding fusion, pose/gait features, face recognition, LLM search, and production-scale deployment are outside the current baseline.

## Current repository state

The checked-out branch is `ProjectDemo1`, tracking `origin/ProjectDemo1`, and the working tree was clean when this guide was written. The workspace contains the two ProjectDemo1 camera videos, annotation CSVs, generated crop images, and an evaluation JSON. The codebase includes processing scripts for detection, tracking, observation selection, embeddings, association, an end-to-end pipeline, API routes, a Streamlit UI, database models, and migrations.

The repository's root README is stale in important places. It describes an early foundation-only state and says the V1 pipeline is not implemented. Later ProjectDemo1 documentation, the scripts, and the generated demo artifacts describe a more advanced state. Treat the current code and actual fresh-run behavior as authoritative. Historical plans and result reports explain intent and prior milestones, but do not establish that the current machine is correctly configured or that reported metrics still reproduce.

The committed evaluation report at `docs/research/findings/demo_v1_results.md` records 34 tracklets, 88 observations and embeddings, 272 cross-camera match records, and 21 global identities for its reported run. These are historical demo results, not a generalization claim. The generated `artifacts/evaluation/demo_v1_results.json` is the local machine's output and should be inspected before relying on it.

## How the repository is organized

- `app/` contains reusable application code, organized around detection, tracking, Re-ID, matching, API, storage, configuration, and UI.
- `scripts/processing/` contains the staged processing entry points and `run_v1_pipeline.py`.
- `scripts/data/` registers sources and prepares data. `scripts/evaluation/` evaluates association. `scripts/demo/` and `scripts/ui/` support manual runs.
- `configs/` defines app, camera/video metadata, and model settings.
- `data/raw/` contains private source video. `data/annotations/` contains participant, route, transition, and video metadata for the demo.
- `artifacts/` contains generated crops and evaluation output. These are local outputs, not source code.
- `alembic/` holds database migrations. `docker-compose.yml` defines the local services, including PostgreSQL with pgvector.
- `tests/` contains unit and integration checks.
- `docs/requirements/` defines requirements and design. `docs/architecture/` covers architecture and data flow. `archive/project-history/planning/` gives scope and phased plans. `docs/guides/` covers setup and workflow. `docs/decisions/ADRs/` records technical decisions. `docs/research/` contains results and later research directions.
- `models/` explains model handling. Model weights should not be committed.

## Technical choices

The documented baseline uses Python 3.11, PyTorch, Ultralytics YOLOv8, ByteTrack, OSNet, OpenCV, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, Streamlit, Docker Compose, and pytest. The dependency notes specifically call out a NumPy 1.x constraint and Windows CPU PyTorch version concerns. Follow the current `requirements.txt` and `docs/guides/development_setup.md` rather than improvising upgrades.

The architecture keeps video/ML processing in Python worker scripts and uses the FastAPI boundary for normal ingestion into storage. PostgreSQL is for structured records and vector search. Configuration and data conventions live in `configs/` and `data/README.md`.

## How to resume safely

### 1. Reorient and preserve the current state

From PowerShell at the repository root:

```powershell
git status --short --branch
git log -5 --oneline --decorate
```

The branch was clean at the time this guide was prepared. If your result differs, inspect and preserve local edits before switching branches or cleaning data. Do not run database-clearing commands until you know whether the local database contains work you need.

### 2. Read the short source documents in this order

1. `archive/project-history/planning/scope_and_definition.md` for what V1 includes and excludes.
2. `docs/architecture/system_architecture.md` and `docs/architecture/data_flow.md` for the system structure.
3. `docs/architecture/module_interfaces.md` for package responsibilities and boundaries.
4. `archive/project-history/planning/incremental_implementation_plan.md` for the phased ProjectDemo1 build and its gates.
5. `archive/project-history/planning/evaluation_and_definition_of_done.md` for evaluation expectations.
6. `docs/guides/development_setup.md` and `docs/guides/GIT_GITHUB_WORKFLOW.md` before running or changing the project.
7. `docs/research/future_work_v2_v3.md` for the later topology-aware direction.

Use `docs/requirements/SRS.md` and `docs/requirements/SDD.md` when you need the fuller requirements or detailed design. Read the relevant ADR when considering a change to a locked technology choice.

### 3. Verify this machine's environment

Check the installed Python and Docker versions, then follow `docs/guides/development_setup.md`. The repo has `.venv` and `.venv-py314` directories, but their presence does not prove either environment works or that they use the supported runtime. The documented runtime is Python 3.11. Do not overwrite an existing environment until you have checked it.

Use the setup guide's environment checks and foundation checks. The intended checks include `python scripts/setup/check_environment.py`, `pytest`, `ruff check .`, `black --check .`, and `docker compose config`. Integration checks and migrations need a working PostgreSQL service. For this orientation, no commands were run that mutate the database or rerun video processing.

### 4. Confirm data and model prerequisites

The workspace currently includes `data/raw/projectdemo1/session_001/cam1.mp4` and `cam2.mp4`, plus annotation CSVs. Confirm they are accessible and match the camera/video configuration before processing. Check `models/README.md` and the configured model path. A `yolov8n.pt` file exists at the repository root, while the model configuration points at `models/yolov8n.pt`. Resolve that path using the project's documented model setup before running inference.

### 5. Reproduce the demo only after reviewing its state

Read the current data registration and processing scripts before executing them. Check whether `.env` is configured, Docker is available, PostgreSQL has the expected schema, and source records already exist. Then follow the precise run sequence in `docs/guides/development_setup.md` and the ProjectDemo1 implementation guide. Avoid `scripts/clear_db_data.py` unless you intentionally want to remove the stored pipeline records. The DB may persist independently of files in Git.

After a successful fresh run, inspect the evaluation output and UI, compare metrics and crops with the historical report, and record any differences with the commit, configuration, model versions, and data used.

## Where to resume project work

First decide whether the immediate goal is to restore a reproducible V1 demo or to advance the research beyond V1. The docs describe V1 as the functioning baseline and topology-aware association as later work. For a V1 restoration, validate setup and reproduce the demo, then fix mismatches in the current pipeline before extending it. For research progression, start from the V2/V3 backlog and evaluation plan, define an experiment with annotated transitions and a held-out protocol, then add topology as a measured association signal against the V1 baseline.

The incremental plan's phase gates should guide work. Convert the next incomplete deliverable into a focused issue, identify its owning module, create a branch, implement and validate the change, and update docs when behavior or interfaces change. Preserve raw video, annotations that identify people, model weights, crops, embeddings, credentials, and runtime databases according to the repository's data-handling guidance.

Do not report improved Re-ID performance from the tiny two-camera demo alone. Separate software pipeline success from identity-association accuracy, and use ground truth and the evaluation definitions for claims.

## Useful entry points

| Need | Start here |
|---|---|
| Understand scope | `archive/project-history/planning/scope_and_definition.md` |
| Understand architecture | `docs/architecture/system_architecture.md`, `data_flow.md`, `module_interfaces.md` |
| Understand execution order | `archive/project-history/planning/incremental_implementation_plan.md` |
| Set up a machine | `docs/guides/development_setup.md` |
| Inspect current pipeline | `scripts/processing/run_v1_pipeline.py` |
| Register demo inputs | `scripts/data/register_sources.py` |
| Evaluate association | `scripts/evaluation/evaluate_association.py` |
| See historical demo findings | `docs/research/findings/demo_v1_results.md` |
| See topology research direction | `docs/research/future_work_v2_v3.md` |
| Understand code boundaries | `docs/architecture/module_interfaces.md` |
| Understand data and model handling | `data/README.md`, `models/README.md`, `artifacts/README.md` |

## Short glossary

- **Detection:** finding person bounding boxes in video frames.
- **Track:** a camera-local sequence of detections believed to be one person.
- **Tracklet:** a finalized segment of a local track, with timestamps and selected observations.
- **Observation:** a selected frame and crop used to represent a tracklet.
- **Embedding:** a numeric appearance representation produced by OSNet and compared by similarity.
- **Association:** deciding whether tracklets from different cameras likely represent the same person.
- **Camera topology:** the physical or learned relationship between cameras, including plausible transitions and travel times. This is future work beyond the documented V1 baseline.

