# Project walkthrough by folder

The project processes recorded footage from multiple cameras and estimates which sightings belong to the same person. It assigns anonymous identities within a processing run.

**The main flow** goes from footage to person detections, then to local tracks, appearance vectors and finally cross-camera identities.

## 1. Start a run

| Folder | Role in the project |
|---|---|
| [web/](web/) | The React interface lets users organize camera recordings into sessions, start processing and review footage with detections and matching evidence. |
| [app/api/](app/api/) | The FastAPI backend handles uploads, session revisions, job requests and progress updates. It also answers requests for playback, search results and identity history. |
| [scripts/processing/](scripts/processing/) | Runs the worker that picks up jobs and coordinates the stages. It starts the camera pipeline, verifies outputs, runs cross-camera matching and prepares playback. |

A **session** groups recordings. A **run** processes those recordings with a particular set of settings. You can use the same session to compare different models.

## 2. Follow a person within one camera

Imagine someone walking past camera 1. These folders turn the footage into a short record of that person's movement.

| Folder | Role in the project |
|---|---|
| [app/pipeline/](app/pipeline/) | Reads recorded video or SCOUT image sequences, sends frames through detection and tracking, and saves the results. It also checks frame order, crop files and appearance vectors before matching begins. |
| [app/detection/](app/detection/) | Uses YOLO to locate people in each frame. Each detection includes a bounding box and a confidence score. |
| [app/tracking/](app/tracking/) | Uses ByteTrack to connect detections across consecutive frames in one camera. The resulting sequence is called a **tracklet**. Each camera assigns its own local IDs. |
| [app/processing/](app/processing/) | Selects clear views of the person from different points in a tracklet and saves the cropped images. The default configuration allows up to three crops per tracklet. |

The similar folder names can be confusing. **scripts/processing/** coordinates the whole job, **app/pipeline/** runs the camera processing loop, and **app/processing/** selects the person images used for comparison.

## 3. Connect sightings across cameras

Suppose camera 1 assigns the person local ID 7 and camera 3 later assigns them local ID 12. The numbers alone tell us nothing about whether the two tracks belong together.

| Folder | Role in the project |
|---|---|
| [app/reid/](app/reid/) | Converts each selected crop into a numerical description of appearance called an embedding. It combines the embeddings into one vector per usable tracklet and compares vectors to find similar-looking people. |
| [app/topology/](app/topology/) | Describes how cameras relate to one another. When the information is available, it uses camera proximity, overlapping views and plausible travel times to adjust a match score or rule out an impossible trip. |
| [app/association/](app/association/) | Decides which tracklets to group together. It compares competing candidates, checks for conflicts and records why matches were accepted or skipped. It can also use ground positions when calibration is available. |
| [app/identity/](app/identity/) | Organizes the grouped tracklets into a time-ordered journey for each anonymous global ID, including camera sightings and representative crops. |

If the system links tracks 7 and 12, both keep their original local IDs and share one global ID within the run.

**Current limitation for uploaded videos** — SCOUT runs use a prepared camera graph. Uploaded recordings start with no known routes between cameras, so the combined scorer falls back to appearance similarity for those routes. The system cannot infer travel distances or times from the uploads alone.

## 4. Save, review and evaluate results

| Folder | Role in the project |
|---|---|
| [app/storage/](app/storage/) | Defines the database tables, connects to PostgreSQL and imports verified results. It links recordings, tracks, appearance vectors and identity memberships so the API can retrieve them later. |
| [app/ui/](app/ui/) | Provides the Streamlit interface for gallery search, camera topology, identity history and offline replay. The main React camera grid lives in [web/](web/). |
| [app/evaluation/](app/evaluation/) | Measures tracking and identity accuracy against reference labels and helps explain matching errors. A run can pass the pipeline's file checks and still match two people incorrectly. |

## Supporting folders

- [app/core/](app/core/) loads shared settings and defines the data structures passed between stages.
- [app/datasets/](app/datasets/) handles the SCOUT dataset's layout and data access.
- [configs/](configs/) holds camera, model, detector, tracker and topology settings, plus example job requests.
- [data/](data/), [models/](models/) and [artifacts/](artifacts/) hold input datasets, model weights and generated results respectively.
- [scripts/data/](scripts/data/) prepares and checks datasets. [scripts/setup/](scripts/setup/) checks the software environment.
- [scripts/training/](scripts/training/) supports model training. [scripts/evaluation/](scripts/evaluation/) runs benchmarks and launches result viewers.
- [alembic/](alembic/) manages database schema changes. [docker/](docker/) contains container setup and database initialization.
- [tests/](tests/) checks Python behavior. [web/tests/](web/tests/) checks browser workflows.
- [docs/](docs/) contains architecture diagrams, setup guides, design decisions and evaluation reports.
