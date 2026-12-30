# Steps 02–03 · Camera grid and person evidence

Use [Cameras](http://127.0.0.1:5173/) on the local machine. The web service uses a same-origin proxy for FastAPI with writes limited to recording sessions. It also links to Streamlit for Person Search, Camera Map and Run explorer.

## Start

From the repository root on the existing SCOUT workstation, preserve the project name and environment file to reuse the database.

~~~powershell
docker compose --env-file artifacts/phase7.env -p scout7 up -d --build --wait
docker compose --env-file artifacts/phase7.env -p scout7 ps
~~~

For a fresh installation, follow the [Phase 8 setup](scout_demo_walkthrough.md). Compose defaults to port 5173 for React, 8501 for Streamlit and 8000 for FastAPI. The existing scout7 project uses 5173, 8577 and 8077 respectively. Override WEB_PORT if needed. An empty database should show an invitation to add footage. Use [Upload videos](recording_sessions.md) to prepare drafts, start processing and open searchable results. Start the stack with **Start Cameras.cmd** to include the native queue worker.

## Review

1. Select a run using the recording selector. Completed saved SCOUT validation is the initial preference. The browser remembers the last selection. Reloading the current URL preserves the frame, layout and camera page.
2. Choose one, two, four or eight tiles. Use the arrows to change camera pages. Expand a camera and press Escape to return. Each timestamp is elapsed sequence time from that camera's clock.
3. Play, step or scrub the recorded samples. The interval between displayed samples is 0.8 seconds. This is a slowed preview and the source frames may be nonconsecutive. Continuous video playback belongs to Step 06.
4. Person Search and Camera Map open the existing run in Streamlit. Use browser Back to return. Offline replay remains available directly through [Streamlit on scout7](http://127.0.0.1:8577/?offline=1).

The preview endpoints are scoped to completed runs, registered cameras and the SCOUT validation interval. Private files remain under `artifacts/replay/`. Restore the cache using the Phase 8 guide if its clock or images are missing. Uploaded video runs link to their existing track evidence.

## Inspect a person

Open the saved validation run at frame 8400. Choose **Camera 01 · Person 237** from **People in view** below the playback controls, or hover over a box to see its person number and select it. Use the list for small or overlapping boxes. It works with the keyboard and when boxes are hidden.

The player pauses. The journey shows four recorded visits across cameras 02, 01, 07 and 06, with three representative crops per visit for this example. The entry selected from replay is highlighted. Compare appearance and topology scores side by side. Expand **All recorded decisions** for paginated topology decisions and reasons. The detection score describes the original detection. Neither the detection score nor the matching scores are calibrated identity probabilities.

Use **Back to cameras**, Escape or browser Back to return. The same frame, camera layout and selected person remain in view. The API derives person numbers from the stored group IDs within a completed run. The same number in another run may refer to someone else.

## Development checks

Run `npm ci` and `npm run build` inside `web/` with Node 24. The optional `npm run dev` targets the scout7 ports. Stop the Compose web service first if using the same port. The production build uses Nginx.

Run `python -m pytest tests/unit/test_camera_previews.py` in the backend environment and `python -m pytest tests/unit/test_streamlit_ui.py` in the Streamlit environment. With Playwright for Python and Chrome installed, run `python web/tests/cameras.py` against the local validation stack. It uses real recordings for playback and browser interception for the empty and disconnected states.

Run `python web/tests/evidence.py` with the same browser setup and the private Step 01 reference file at `artifacts/ui-reference-a51913b/query.json`. It compares the saved rankings and journey, checks overlay coordinates and exercises both selection methods.

To roll back the UI switch, stop only the web service and open the original Streamlit URL. No database migration is required.
