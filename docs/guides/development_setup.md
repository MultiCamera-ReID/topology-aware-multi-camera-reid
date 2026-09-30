# Getting Started Guide (Baseline V1)

This document is the definitive guide for setting up and running the Topology-Aware Multi-Camera ReID project on a new machine. It walks you through cloning the repository, installing dependencies, spinning up the database, running the pipeline, and launching the user interface.

---

## 1. Prerequisites

Before getting started, ensure you have the following installed on your target machine:
- **Git**
- **Python 3.11.x** (This is the supported runtime)
- **Docker Desktop** (with Docker Compose v2)
- Appropriate NVIDIA Drivers (Optional, but highly recommended if running with a GPU)

Verify your installations:
```powershell
git --version
python --version
docker --version
docker compose version
```

---

## 2. Clone the Repository

Clone the project to your local workspace:

```powershell
git clone <REPOSITORY_URL>
cd topology-aware-multi-camera-reid
```

---

## 3. Set up the Python Virtual Environment

We strongly recommend using a virtual environment (`.venv`) to isolate the dependencies for this project.

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pip install torchreid streamlit pandas
```

### Linux / WSL
```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
python -m pip install torchreid streamlit pandas
```

> **Note**: `torchreid` will automatically download the pretrained `osnet_x1_0` weights on its first run.

---

## 4. Configure the Environment

The project relies on environment variables defined in a `.env` file. We have provided an example to get you started.

Copy the `.env.example` file to create your own `.env`:
```powershell
Copy-Item .env.example .env
```
*(On Linux/WSL: `cp .env.example .env`)*

Inside `.env`, ensure the following are set (adjust if you have specific ports):
```dotenv
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=reid_db
POSTGRES_USER=reid_user
POSTGRES_PASSWORD=your_secure_password
```

---

## 5. Start the PostgreSQL Database (Docker)

The project requires a PostgreSQL database with the `pgvector` extension to store topologies, tracking data, and embeddings.

Start the database container using Docker Compose:
```powershell
docker compose up -d postgres
```

Verify that the database is running:
```powershell
docker ps
```
You should see `pgvector/pgvector:pg16` running and listening on port `5432`.

---

## 6. Apply Database Migrations (Alembic)

With the database running, we need to build the schemas and tables required for the V1 pipeline. 
Run Alembic from your active virtual environment:

```powershell
alembic upgrade head
```

If successful, you will see Alembic applying the `initial_v1_schema` revision.

---

## 7. Run the End-to-End V1 Pipeline

Now that the environment and database are ready, you can run the offline pipeline. This pipeline orchestrates the entire ReID workflow on the provided demo dataset (`projectdemo1`).

### Step 7.1: Register the Cameras and Videos
Before processing, we must declare our cameras and videos to the database:
```powershell
python scripts/data/register_sources.py
```

### Step 7.2: Run the Pipeline
The end-to-end pipeline executes detection, camera-local tracking, crop generation, embedding extraction, and cross-camera association.
```powershell
python scripts/processing/run_v1_pipeline.py
```
*Depending on your hardware, this might take a few minutes to process the raw video frames and generate embeddings.*

---

## 8. Evaluate and View Results

Once the pipeline completes, you can evaluate the metrics or explore the results visually.

### Compute Evaluation Metrics
To calculate metrics (total tracklets, extracted embeddings, and global identity groups):
```powershell
python scripts/evaluation/evaluate_association.py
```
This writes a summary JSON report to `artifacts/evaluation/demo_v1_results.json`.

### Launch the Streamlit User Interface
To visually inspect the final clustered identities and cross-camera bounding box crops, start the Streamlit application:

```powershell
python -m streamlit run app/ui/streamlit_app.py
```

This will automatically open your web browser to `http://localhost:8501`. 
From the sidebar, select a **Global Identity** to view the synchronized crops of that individual across different camera feeds!

---

## 9. Shutting Down

When you are finished, you can stop the Streamlit server in your terminal by pressing `Ctrl+C`.

To shut down the Docker database:
```powershell
docker compose down
```
*(Note: Omitting the `-v` flag ensures that your database volume is persisted for your next session).*
