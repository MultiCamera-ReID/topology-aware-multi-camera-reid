# Person gallery and image search

Run **Start Cameras.cmd** and keep its worker window open. Restart the launcher after updating an older installation so the API, web build and native worker use the same version. Select **Person Search** and a completed recording.

- Enter a person number from the camera overlay, or browse by camera and time. Time inputs use seconds on the recorded timestamp axis. A sighting qualifies if its track overlaps the inclusive interval. The camera count filter uses whole-recording coverage. Cards summarize the qualifying tracks. Each track counts as one sighting.
- Paste an image, drop it on the page or use the file picker. JPEG, PNG and WebP are supported up to 8 MiB and 16 megapixels. Select a numbered person, drag a replacement crop or use the full image. If detection finds nobody, draw the crop manually.
- Select **Search crop**. Results include same-camera matches. Each person appears once, ranked by the best cosine similarity among matching tracks. The display crop balances similarity with saved quality and an estimate of visibility from overlapping boxes. Overlap cannot establish which person is in front.
- The 0.80 cosine cutoff is provisional. It has not been calibrated for external screenshots. **Show lower-ranked results** reveals weaker candidates. Check the evidence before interpreting a match.
- **Clear image search** returns to browsing. A successful search releases the browser image and retains scores in page memory. Failed submissions keep the image available for retry until cleared or replaced.

## Local operation

The trusted loopback API uses a single process and an in-memory queue with three outstanding requests and a 120-second timeout. The native queue worker runs detection and encoding in isolated worker processes. Images travel through memory and standard input. No query image is added to recording storage. The browser proxy permits image requests for a run and keeps worker POST routes private to the local API. Do not expose the local API on a shared network.

Detection uses the pipeline detector. Encoding resolves the completed run's model fingerprint and uses the existing frozen or registered stage-two visual encoder. Missing or changed checkpoints fail the request. Retrieval compares every compatible vector in the run before grouping, so cost grows with the number of tracks.

## Verification

Run the Python unit suite. Build the web app with npm run build in web, then run python web/tests/image_search.py from the repository root with Playwright and Chrome available. The browser test intercepts requests with synthetic data. It checks selection, crop dimensions, grouping, time filtering, weak results, drop, manual cropping, clearing and narrow layout.

For live validation, use an approved multi-person screenshot with a completed local recording. Check the selected subject against evidence, repeat with an absent subject, and verify same-camera retrieval. Record false matches before changing the cutoff. Keep sealed test footage closed.
