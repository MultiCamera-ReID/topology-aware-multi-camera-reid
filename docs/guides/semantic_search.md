# Search by description

Run **Start Cameras.cmd**, open **Person Search** and select a completed recording. Enter a short English description under **Appearance** and choose **Search description**. Try “person wearing a red jacket” or “person carrying a red backpack”. The selected card opens the original evidence. Back to results retains the query and filters.

For combined search, run **Search crop** first. Enter the description, leave **Combine with last image search** checked and select **Search image and text**. Only per-track scores from that recording remain in the browser after the image search. Clear description returns to the image ranking. Clear image search removes the scores. Switching recordings resets query state.

For a known location and time, select **Use as search anchor** in a visit or enter an anchor camera and timestamp in recording seconds. Camera and time filters restrict which tracks are shown. An anchor instead provides a small ranking preference for supported travel times. Unanchored searches cover the entire recording. The gallery keeps one card per predicted group and selects the best matching saved crop for the winning track.

## Setup and recovery

Use the existing Python 3.11 worker with the updated `requirements-worker.lock` including ftfy, regex and wcwidth. The native launcher starts the semantic worker alongside the image and processing workers. The API uses a single process for transient queries. Keep the stack on trusted loopback interfaces.

Alembic revision `0004_semantic` adds two tables. Completed video runs and the saved validation recording enter the queue automatically. For other completed samples select **Build text index**. Indexing uses up to sixteen saved crops at a time and checks for queries between batches. Saved vectors survive restarts. A failed batch pauses that run until **Retry indexing**. Check the CLIP checkout, weights and saved crop files first. No tracking, association or uploads need to be repeated. Image and number lookup remain independent. A recording with zero saved crops cannot support text retrieval.

## Ranking and limits

The worker verifies the configured CLIP revision, ViT-B/16 weights and BPE vocabulary. It pads RGB crops to 224 pixels square, applies CLIP normalization and uses the projected class token from the native 14 by 14 patch grid. The paired text tower uses at most 75 content tokens. Both projections are L2 normalized. The semantic fingerprint is independent of the 1,280-dimensional identity encoder. PostgreSQL compares all 512-dimensional crop vectors scoped by run and fingerprint, keeping the maximum cosine per track and breaking ties by quality then frame.

Text acceptance uses a provisional floor that rises logarithmically from 0.27 for eight tracks to 0.31 for 1,308 tracks. From 30 tracks it also requires at least the mean plus two standard deviations. Combined ranking averages standardized image and text scores. It requires text cosine of at least 0.27, above-average or equal image evidence and a combined score of at least one. From 30 tracks it additionally requires image cosine of at least 0.80 and combined score of at least two. Tiny or constant distributions use the two cosine floors of 0.27 and 0.80. Rejected candidates remain available through **Show lower-ranked results**.

Only directed SCOUT geometry with a supported travel interval or overlapping cameras gives a ranking adjustment of 0.003. It cannot change acceptance. Missing times, unknown graphs and sparse routes retain appearance ranking.

These scores are retrieval signals. Verify footage before interpreting a match. Small or dark crops, lookalike clothing, partial views, negation, rare objects and assigning a colour to the right garment or bag are unreliable. The model may match an object in the background. It does not answer questions about a person's identity, motives or actions across time.

## Validation

Run `.venv-worker/Scripts/python.exe -m scripts.evaluation.semantic_search` from the project root with the approved SCOUT validation artifacts. The script compares three separate eight-track galleries. The final gallery was held out from the fusion choice. It covers clothing colours, outerwear, similar dark outfits, glasses, a backpack and carried items. Each image query uses another saved frame of the same track. One intended track per prompt is scored, so other plausible outfits receive no credit. These are target hit counts before acceptance and separate counts of targets clearing the cutoff.

| Held-out mode | First | Top five | Target accepted | Negative queries returning candidates |
|---|---:|---:|---:|---:|
| Text | 6/8 | 8/8 | 7/8 | 0/3 |
| Image | 6/8 | 8/8 | 2/8 | 0/8 |
| Combined | 7/8 | 8/8 | 7/8 | 0/3 |

Text negatives describe a construction helmet, surfboard or ball gown. Image negatives exclude the source track. Combined negatives pair an image with a missing attribute. The standardized fusion method achieved 6/8 first on development and 7/8 on held-out queries. Reciprocal rank fusion achieved 5/8 and 6/8 respectively. Reranking three image candidates by text achieved 6/8 and 6/8. The small sample cannot establish deployment accuracy.

The full saved run contained 3,660 crops across 1,308 indexed tracks. The first large-gallery test gave false hits for an orange helmet, yellow surfboard and purple gown. This motivated the gallery-size adjustment. Afterward, new silver astronaut suit and pink cowboy hat checks returned no confident match, but a violin query returned one incorrect candidate. A black backpack query also ranked a red backpack first. Warm anchored text API requests took approximately 1.1 to 1.3 seconds on the local CPU in a five-query check. Large-gallery thresholds remain provisional.

Run the main Python unit suite and build the web app. With Playwright and Chrome installed, run `python web/tests/image_search.py` for synthetic UI coverage and `python web/tests/semantic_live.py` against the indexed local validation run. The live combined query uses a saved gallery crop as a functional smoke test. It is excluded from the held-out metrics. No sealed test footage is needed.
