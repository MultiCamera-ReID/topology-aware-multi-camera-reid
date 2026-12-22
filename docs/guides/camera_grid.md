# Step 02 · Camera grid

Use [Cameras](http://127.0.0.1:5173/) on the local machine. The web service uses a read-only same-origin proxy for FastAPI. It also links to Streamlit for Person Search, Camera Map and Run explorer.

## Start

From the repository root on the existing SCOUT workstation, preserve the project name and environment file to reuse the database.

~~~powershell
docker compose --env-file artifacts/phase7.env -p scout7 up -d --build --wait
docker compose --env-file artifacts/phase7.env -p scout7 ps
~~~

For a fresh installation, follow the [Phase 8 setup](phase_8.md). Compose defaults to port 5173 for React, 8501 for Streamlit and 8000 for FastAPI. The existing scout7 project uses 5173, 8577 and 8077 respectively. Override WEB_PORT if needed. An empty database should show an invitation to add footage. Use the [native processing workflow](phase_7_api.md) for new recordings until browser uploads are implemented.

## Review

1. Select a run using the recording selector. Completed saved SCOUT validation is the initial preference. The browser remembers the last selection. Reloading the current URL preserves the frame, layout and camera page.
2. Choose one, two, four or eight tiles. Use the arrows to change camera pages. Expand a camera and press Escape to return. Each timestamp is elapsed sequence time from that camera's clock.
3. Play, step or scrub the recorded samples. The interval between displayed samples is 0.8 seconds. This is a slowed preview and the source frames may be nonconsecutive. Full video playback and interactive boxes belong to later steps.
4. Person Search and Camera Map open the existing run in Streamlit. Use browser Back to return. Offline replay remains available directly through [Streamlit on scout7](http://127.0.0.1:8577/?offline=1).

The preview endpoints are scoped to completed runs, registered cameras and the SCOUT validation interval. Private files remain under `artifacts/replay/`. Restore the cache using the Phase 8 guide if its clock or images are missing. Uploaded video runs link to their existing track evidence.

## Development checks

Run `npm ci` and `npm run build` inside `web/` with Node 24. The optional `npm run dev` targets the scout7 ports. Stop the Compose web service first if using the same port. The production build uses Nginx.

Run `python -m pytest tests/unit/test_camera_previews.py` in the backend environment and `python -m pytest tests/unit/test_streamlit_ui.py` in the Streamlit environment. With Playwright for Python and Chrome installed, run `python web/tests/cameras.py` against the local validation stack. It uses real recordings for playback and browser interception for the empty and disconnected states.

To roll back the UI switch, stop only the web service and open the original Streamlit URL. No database migration is required.
