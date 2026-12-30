# SCOUT faculty walkthrough

Run from the repository root. Keep this session on loopback and use only approved private validation media and reserved faculty scores. Keep the sealed test closed.

## Docker handoff on a fresh checkout

Use Docker Compose from the repository root. For a new local stack, copy .env.example to .env if .env does not already exist and set a unique POSTGRES_PASSWORD. Keep existing project names, credentials and volumes when resuming a stack. Never commit .env or private artifacts.

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

With default ports, open [Run explorer](http://127.0.0.1:8501). A new database should show an empty run list. A connection error is unexpected. On failure, inspect `docker compose logs --tail=80 ui backend`.

Git excludes the private cache. Without it, Offline replay and Faculty cases should display a recovery warning. To check playback without private data, run the synthetic tests inside a disposable UI container. Alternatively use the CI test suite.

```powershell
docker compose run --rm --no-deps -v ./tests:/app/tests:ro ui sh -c "python -m pip install pytest && python -m pytest -q tests/unit/test_streamlit_ui.py"
```

For real replay, restore the authorized artifacts/replay folder on the Docker host before startup. Compose mounts it read-only. Open [Docker offline replay](http://127.0.0.1:8501/?offline=1). For UI-only startup with the same .env, use `docker compose up -d --build --no-deps ui`. Connected runs also require a populated database and the corresponding run artifacts. Stop the stack with `docker compose stop` to preserve the database.

## Recorded walkthrough

With the main Python environment active, run this in PowerShell. The local UI environment on this workstation can be activated with `.venv/Scripts/Activate.ps1`.

```powershell
python -m streamlit run app/ui/streamlit_app.py --server.address 127.0.0.1 --server.port 8577 --server.headless true --browser.gatherUsageStats false
```

Open [Offline replay](http://127.0.0.1:8577/?offline=1). If the Phase 7 stack already serves the updated UI on 8577, use that instance instead.

1. Allow one minute for replay. Check both camera headings show frame 8400. Press Next and Previous, then play and pause. Both panels should advance together. Times are camera-specific. Colours indicate predicted groups within the recording.
2. Allow two minutes for Faculty cases. Read the top two cosine scores before revealing each reference. The examples cover a correct first result, a close ranking with different people and a wrong first result. These are selected retrieval examples using reference boxes. They do not measure tracking accuracy.

## Connected review

Follow the [processing guide](local_execution_and_api.md) to start services and register or resume a validation job. For a separate native UI, set API_BASE_URL to the API address in the launching shell before starting Streamlit. The default API port is 8000.

1. Select Run explorer and check the worker state and saved stages. Choose a completed validation run covering frame 8400.
2. Pause replay, select a visible person and open person search. Compare cosine and topology rankings for that query. Inspect rejected candidates and follow a predicted journey in timestamp order. Never correct a prediction during review.
3. Open Performance & topology. Confirm the encoder ID, coverage and directed routes. Reference metrics appear only for scored runs.

## Recovery

- On connection failure, check the readiness endpoint in the processing guide and retry. Both recorded modes work independently of the API.
- For empty results, return to track page 1 or choose another camera. A missing descriptor can prevent search. Video runs use recorded crops.
- Restore the approved private artifacts/replay folder if missing. Offline playback needs clock.json and offline JPEGs. Connected replay uses frames JPEGs. Faculty cases use cases.json.
- On a fully provisioned machine with the Phase 5.1 and 6 outputs, pilot manifest, frozen encoder and SCOUT_ROOT configured, rebuild only the missing set using the corresponding command below.

```powershell
python -m scripts.processing.prepare_replay --root $env:SCOUT_ROOT
python -m scripts.processing.faculty_cases --root $env:SCOUT_ROOT
```

Stop a native session with Ctrl+C. Restart with the same command and reselect the saved run.
