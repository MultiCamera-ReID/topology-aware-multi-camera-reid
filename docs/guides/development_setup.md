# Getting Started Guide (Baseline V1) — Comprehensive Edition

This document is the **definitive, battle-tested guide** for setting up and running the Topology-Aware Multi-Camera ReID project on a new Windows machine. It documents every real problem encountered during development — dependency conflicts, DLL crashes, database locks, and more — along with their exact solutions.

> **Platform:** This guide is written for **Windows 10/11 (PowerShell)**. Linux/WSL notes are included where relevant.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Clone the Repository](#2-clone-the-repository)
3. [Set up the Python Virtual Environment](#3-set-up-the-python-virtual-environment)
4. [Install Dependencies — Step by Step](#4-install-dependencies--step-by-step)
5. [Configure the Environment](#5-configure-the-environment)
6. [Start the PostgreSQL Database](#6-start-the-postgresql-database)
7. [Apply Database Migrations](#7-apply-database-migrations)
8. [Add Demo Video Data](#8-add-demo-video-data)
9. [Run the End-to-End V1 Pipeline](#9-run-the-end-to-end-v1-pipeline)
10. [Evaluate and View Results](#10-evaluate-and-view-results)
11. [Shutting Down](#11-shutting-down)
12. [Known Issues & Troubleshooting Reference](#12-known-issues--troubleshooting-reference)
13. [Utility Scripts](#13-utility-scripts)

---

## 1. Prerequisites

Before getting started, ensure you have the following installed on your machine:

| Requirement | Version | Notes |
|---|---|---|
| **Git** | Any recent | For cloning the repo |
| **Python** | **3.11.x exactly** | ⚠️ Do NOT use 3.12, 3.13, or 3.14 — see [Known Issues](#python-version-must-be-311x) |
| **Docker Desktop** | With Compose v2 | For the PostgreSQL database |
| NVIDIA Drivers | Optional | Only needed for GPU acceleration |

### Verify your installations

```powershell
git --version
python --version       # Must print 3.11.x
docker --version
docker compose version
```

### ⚠️ Critical: Python Version

**Python 3.11.x is the only supported runtime.** Do not use any other version.

- Python 3.12+ breaks `torchreid` C-extensions
- Python 3.13/3.14 causes `OSError: [WinError 1114]` DLL load failures with PyTorch, regardless of VC++ Redistributable state
- If you have multiple Python versions, ensure `python --version` returns `3.11.x` before proceeding

Download Python 3.11 from: https://www.python.org/downloads/release/python-3118/

---

## 2. Clone the Repository

```powershell
git clone <REPOSITORY_URL>
cd topology-aware-multi-camera-reid
```

---

## 3. Set up the Python Virtual Environment

Always use a virtual environment to isolate project dependencies.

```powershell
# Create the virtual environment using Python 3.11
python -m venv .venv

# Activate it
.\.venv\Scripts\Activate.ps1

# Upgrade pip first
python -m pip install --upgrade pip
```

> **Linux/WSL:**
> ```bash
> python3.11 -m venv .venv
> source .venv/bin/activate
> pip install --upgrade pip
> ```

### Verify the venv is active

Your terminal prompt should be prefixed with `(.venv)`. All subsequent `python` and `pip` commands in this guide assume the venv is active.

---

## 4. Install Dependencies — Step by Step

> ⚠️ **Do NOT just run `pip install -r requirements.txt` blindly.** Several packages have version conflicts that must be resolved in a specific order. Follow these steps exactly.

### Step 4.1 — Install PyTorch (CPU, pinned version)

```powershell
pip install torch==2.2.2+cpu torchvision==0.17.2+cpu --index-url https://download.pytorch.org/whl/cpu
```

**Why this specific version?**
- PyTorch 2.3+ and any version ≥ 2.14 on Windows causes `OSError: [WinError 1114] A dynamic link library (DLL) initialization routine failed` when importing `torch` — even with the latest VC++ Redistributable installed
- `torch==2.2.2+cpu` is the last stable CPU-only version that loads cleanly on Windows 10/11

### Step 4.2 — Install numpy (pinned below 2.0)

```powershell
pip install "numpy<2"
```

**Why pin numpy?**
- `torchreid` and `opencv-python` have a conflict: newer `opencv-python` requires `numpy>=2`, but `torchreid`'s C-extensions are compiled against `numpy<2` ABI
- Installing `numpy<2` (resolves to `1.26.4`) resolves this conflict
- Install this BEFORE opencv to prevent pip from pulling in `numpy>=2`

### Step 4.3 — Install the remaining requirements

```powershell
pip install -r requirements.txt
```

### Step 4.4 — Install torchreid and its missing dependencies

`torchreid` is not on PyPI and has undeclared dependencies. Install them explicitly:

```powershell
pip install torchreid
pip install gdown yacs scipy
```

**Why these extras?**
- `gdown`: required by `torchreid` internals for downloading pretrained weights
- `yacs`: configuration library used by `torchreid` model definitions
- `scipy`: used by `torchreid` metrics; not declared in its `setup.py`

### Step 4.5 — Install tensorboard

```powershell
pip install tensorboard
```

`torch.utils.tensorboard` is imported at module load time by `torchreid/reid/engine/engine.py`. Without `tensorboard`, every `import torchreid` fails with `ModuleNotFoundError`.

### Step 4.6 — Install remaining tools

```powershell
pip install streamlit pandas psycopg2-binary python-dotenv alembic
```

### Full install order summary (copy-paste safe)

```powershell
pip install torch==2.2.2+cpu torchvision==0.17.2+cpu --index-url https://download.pytorch.org/whl/cpu
pip install "numpy<2"
pip install -r requirements.txt
pip install torchreid
pip install gdown yacs scipy tensorboard
pip install streamlit pandas psycopg2-binary python-dotenv alembic
```

---

## 5. Configure the Environment

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

*(Linux/WSL: `cp .env.example .env`)*

Edit `.env` and fill in your values:

```dotenv
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=reid_db
POSTGRES_USER=reid_user
POSTGRES_PASSWORD=your_secure_password

API_HOST=127.0.0.1
API_PORT=8000

STREAMLIT_PORT=8501
API_BASE_URL=http://127.0.0.1:8000
DATA_ROOT=./data
MODEL_ROOT=./models
CONFIG_ROOT=./configs
```

> **Note:** The `POSTGRES_USER` and `POSTGRES_PASSWORD` you set here must match the values in `docker-compose.yml`. The default in the repo is `reid_user` / `faith` — change both if you want a custom password.

---

## 6. Start the PostgreSQL Database

This project uses PostgreSQL with the `pgvector` extension. Docker is the recommended way to run it.

```powershell
docker compose up -d postgres
```

Verify it is running:

```powershell
docker ps
```

You should see a container based on `pgvector/pgvector:pg16` listening on port `5432`.

> **Troubleshooting:** If port 5432 is already in use (e.g., a local Postgres installation), either stop the local service or change `POSTGRES_PORT` in your `.env` and update `docker-compose.yml` to match.

---

## 7. Apply Database Migrations

With the database running, apply the schema:

```powershell
alembic upgrade head
```

Expected output:
```
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 16a8d7eaf58d, Alembic revision template.
```

### ⚠️ If Alembic hangs or freezes

If `alembic upgrade head` runs but never returns (cursor just blinks), your database has a **stuck lock** from a previous interrupted session. Fix it:

```powershell
# Kill all stuck sessions on the database
python scripts/check_locks.py
```

Then retry `alembic upgrade head`.

### ⚠️ If you get "Can't locate revision"

The migrations table may be in a broken state. Reset it cleanly:

```powershell
alembic downgrade base
alembic upgrade head
```

> **Warning:** `alembic downgrade base` drops all tables. Only do this on a fresh setup or if you intend to wipe all data.

---

## 8. Add Demo Video Data

The pipeline expects video files at a specific path. Create the directory structure and place your videos there:

```
data/
└── raw/
    └── projectdemo1/
        └── session_001/
            ├── cam1.mp4
            └── cam2.mp4
```

Create the directories:

```powershell
New-Item -ItemType Directory -Force -Path "data\raw\projectdemo1\session_001"
```

*(Linux/WSL: `mkdir -p data/raw/projectdemo1/session_001`)*

Then copy or move your demo video files into that folder. The filenames must be `cam1.mp4` and `cam2.mp4` to match the `scripts/data/register_sources.py` configuration.

---

## 9. Run the End-to-End V1 Pipeline

### Step 9.1 — Register cameras and videos

This registers the camera metadata and video file references in the database:

```powershell
python scripts/data/register_sources.py
```

Expected output:
```
Registering camera: CAM_01
Registering camera: CAM_02
Registering video: data/raw/projectdemo1/session_001/cam1.mp4
Registering video: data/raw/projectdemo1/session_001/cam2.mp4
```

> If you see `"already registered"` messages, that's fine — it means you've run this before.

### Step 9.2 — Run the pipeline

```powershell
python scripts/processing/run_v1_pipeline.py
```

This single command runs the full pipeline:
1. **Detection & Tracking** — YOLOv8 detects people; ByteTrack assigns local track IDs per camera
2. **Observation Selection** — selects the best-quality frames per tracklet
3. **Crop Saving** — saves person bounding-box images to `artifacts/crops/`
4. **Embedding Extraction** — OSNet extracts 512-dim ReID feature vectors
5. **Database Ingestion** — stores tracklets, observations, embeddings, and crop paths
6. **Global Association** — clusters tracklets across cameras into global identities

Expected output:
```
Starting End-to-End V1 Pipeline...
Found 2 videos.
Successfully loaded imagenet pretrained weights from "...osnet_x1_0_imagenet.pth"
Processing video <id> from camera <id>
  Running detection and tracking...
  Generated 22 tracklets.
  Extracting observations...
  Selected 68 observations.
  Extracting embeddings...
  Saving to database...
  Finished processing video <id>
...
Running Global Association...
Global Association complete.
Pipeline finished successfully.
```

**Runtime:** ~1–3 minutes on a modern CPU (Intel i5-13th Gen or equivalent).

> **First run only:** `torchreid` will download the `osnet_x1_0_imagenet.pth` weights (~5MB) to `~/.cache/torch/checkpoints/`. This requires an internet connection on first run only.

### ⚠️ If the pipeline hangs silently after loading the model

This is the DB lock problem again. Kill the process (`Ctrl+C`), run:

```powershell
python scripts/check_locks.py
```

Then re-run the pipeline.

### ⚠️ If you need to re-run the pipeline from scratch

Running the pipeline twice on the same DB data will cause duplicate-key errors. Clear the data first:

```powershell
python scripts/clear_db_data.py
python scripts/data/register_sources.py
python scripts/processing/run_v1_pipeline.py
```

---

## 10. Evaluate and View Results

### Evaluate metrics

```powershell
python scripts/evaluation/evaluate_association.py
```

This writes a summary to `artifacts/evaluation/demo_v1_results.json`:

```json
{
  "track_and_tracklet_count": 34,
  "observation_count": 88,
  "embedding_count": 88,
  "cross_camera_matches": ...,
  "unique_identities": ...
}
```

### Launch the Streamlit UI

```powershell
python -m streamlit run app/ui/streamlit_app.py
```

Open your browser at `http://localhost:8501`.

**Using the UI:**
- The **sidebar** lists all discovered global identities
- Select one to view person crops grouped by camera
- Use the **🔄 Refresh Data** button after re-running the pipeline (without restarting Streamlit)

> **Note:** Always run Streamlit from the **project root directory** (`topology-aware-multi-camera-reid/`). The crop image paths stored in the database are relative to the project root. Running from a different directory will cause "crop file not found" messages.

---

## 11. Shutting Down

Stop Streamlit: press `Ctrl+C` in its terminal.

Stop the database:

```powershell
docker compose down
```

> Omit the `-v` flag to keep your database volume (data persists for next session). Add `-v` to fully wipe all data.

---

## 12. Known Issues & Troubleshooting Reference

This section documents every real problem encountered during development, with exact solutions.

---

### Python version must be 3.11.x

**Symptom:** `OSError: [WinError 1114] A dynamic link library (DLL) initialization routine failed` when running `import torch`

**Cause:** PyTorch binaries for Windows 3.12+ have DLL initialization issues with `c10.dll`. Python 3.13/3.14 makes this worse.

**Solution:** Use Python 3.11.x. Install it from https://www.python.org/downloads/release/python-3118/ and recreate your `.venv` with it.

---

### WinError 1114 / c10.dll crash on import torch

**Symptom:**
```
OSError: [WinError 1114] A dynamic link library (DLL) initialization routine failed.
...
File "...\torch\lib\c10.dll"
```

**Cause:** PyTorch 2.3+ Windows binaries have known issues loading `c10.dll` regardless of Visual C++ Redistributable version.

**Solution:** Downgrade to `torch==2.2.2+cpu`:
```powershell
pip uninstall torch torchvision -y
pip install torch==2.2.2+cpu torchvision==0.17.2+cpu --index-url https://download.pytorch.org/whl/cpu
```

---

### numpy ModuleNotFoundError / _multiarray_umath

**Symptom:**
```
ModuleNotFoundError: No module named 'numpy._core._multiarray_umath'
```

**Cause:** numpy 2.x ABI is incompatible with `torchreid` C-extensions compiled for numpy 1.x.

**Solution:**
```powershell
pip install "numpy<2"
```

---

### ModuleNotFoundError: No module named 'tensorboard'

**Symptom:** Importing `torchreid` fails because `torchreid/reid/engine/engine.py` unconditionally imports `from torch.utils.tensorboard import SummaryWriter`.

**Solution:**
```powershell
pip install tensorboard
```

---

### ModuleNotFoundError: No module named 'scipy' / 'gdown' / 'yacs'

**Symptom:** Various `torchreid` internal imports fail.

**Solution:** These are undeclared dependencies of `torchreid`:
```powershell
pip install scipy gdown yacs
```

---

### Alembic hangs / freezes (never returns)

**Symptom:** `alembic upgrade head` or `alembic downgrade base` starts but the cursor just blinks forever.

**Cause:** A previous Python process (pipeline, Streamlit, or an interrupted Alembic run) left an open transaction holding a DDL lock on the database tables.

**Solution:**
```powershell
python scripts/check_locks.py
```

This script finds and terminates all stuck Postgres sessions. Then retry your Alembic command.

---

### Streamlit shows "Crop missing for Frame X"

**Symptom:** The UI displays `Crop missing for Frame N` instead of person images.

**Causes & Solutions:**

| Cause | Solution |
|---|---|
| Pipeline ran before the crop-saving fix was applied | Re-run: `python scripts/clear_db_data.py`, then re-register and re-run pipeline |
| Streamlit is run from the wrong directory | Always run from the **project root** |
| Stale cached DB session in Streamlit | Click **🔄 Refresh Data** in the sidebar, or restart Streamlit |

---

### "Video already registered" / Duplicate key errors

**Symptom:** `register_sources.py` prints "already registered" or the pipeline crashes with a unique constraint violation.

**Cause:** Data from a previous run is still in the database.

**Solution:** Clear existing data before re-running:
```powershell
python scripts/clear_db_data.py
python scripts/data/register_sources.py
python scripts/processing/run_v1_pipeline.py
```

---

### Cython evaluation warning

**Symptom:**
```
UserWarning: Cython evaluation (very fast so highly recommended) is unavailable, now use python evaluation.
```

**Cause:** `torchreid`'s optional Cython-compiled rank evaluation module is not compiled.

**Impact:** None — this only affects evaluation speed during *training*, not inference. The pipeline works correctly.

---

## 13. Utility Scripts

These helper scripts were created during development to manage the database:

| Script | Purpose |
|---|---|
| `scripts/check_locks.py` | Lists active Postgres sessions and terminates any stuck ones. Run this when Alembic or the pipeline hangs. |
| `scripts/clear_db_data.py` | Deletes all pipeline data rows (cameras, videos, tracklets, observations, embeddings, identities) without dropping the schema. Run before re-executing the pipeline. |
| `scripts/data/register_sources.py` | Registers the demo cameras and video files in the database. Must be run before the pipeline. |
| `scripts/processing/run_v1_pipeline.py` | Main end-to-end pipeline. Runs detection, tracking, embedding, and association. |
| `scripts/evaluation/evaluate_association.py` | Computes summary metrics and saves to `artifacts/evaluation/demo_v1_results.json`. |

---

## Quick Reference — Full Setup Sequence

For a fresh clone on a new machine, run these commands in order:

```powershell
# 1. Create and activate venv (Python 3.11 only)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# 2. Install dependencies in the correct order
pip install torch==2.2.2+cpu torchvision==0.17.2+cpu --index-url https://download.pytorch.org/whl/cpu
pip install "numpy<2"
pip install -r requirements.txt
pip install torchreid
pip install gdown yacs scipy tensorboard
pip install streamlit pandas psycopg2-binary python-dotenv alembic

# 3. Configure environment
Copy-Item .env.example .env
# Edit .env with your DB password

# 4. Start database
docker compose up -d postgres

# 5. Apply schema
alembic upgrade head

# 6. Add demo videos to data/raw/projectdemo1/session_001/
#    (cam1.mp4 and cam2.mp4)

# 7. Register sources and run pipeline
python scripts/data/register_sources.py
python scripts/processing/run_v1_pipeline.py

# 8. View results
python scripts/evaluation/evaluate_association.py
python -m streamlit run app/ui/streamlit_app.py
```
