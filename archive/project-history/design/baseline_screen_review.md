# Step 01 · Baseline and screen review

Open [camera-review.html](camera-review.html) directly in a browser. It works offline with synthetic illustrations. The proposed design uses a white canvas, turquoise actions, top navigation and a session selector. The scope is screen layout and navigation. Search, uploads, clipboard input, processing, graph editing, playback and exports are simulated. No real data enters the preview.

## Two walkthroughs

1. **Upload first.** From the session selector choose **New session**. Choose **Upload camera videos**, review the four example files, then **Simulate processing** and **Preview completed grid**. Select a camera tile to inspect its highlighted person.
2. **Search first.** Choose **Person Search**. Try the sample description or **Paste example** and choose a sample crop. Select a card, choose **Lock person**, then **Timeline** and **Person Map**. Hover, focus or tap West hall to inspect the uncertain link. Choose **Export** to review report options.

Use **Review state** at the bottom to inspect all 16 layouts, including partial footage, a connection error, no match and unavailable scores. Use **Camera Map** for the session graph. The personal route stays within the selected person's view. The timeline and path are illustrations, not measured movement or probabilities.

## Screen decisions for review

- Start with cameras when a session has recordings. Reserve the upload-first page for an empty session. A connection error offers retry.
- Use two columns for desktop camera footage and one on narrow screens. Candidate cards use four columns on desktop and two on narrow screens.
- Keep the representative image, person number and time range together. Keep uncertain sightings visually distinct and use similarity scores rather than percentages.
- Keep the camera graph separate from a locked person's visits. Distinguish uncertain transitions with a dashed line and a text label. Keep image inclusion off by default in the export preview.

Confirm the landing layout, search card density and placement of Lock person before building the production components. The preview uses SCOUT and North campus as temporary labels.

## Reference and checks

The reference revision is `a51913ba2b47f24453395500b6f6509009bd87fb`. The existing scout7 stack uses loopback ports 8577 for Streamlit, 8077 for FastAPI and 55437 for PostgreSQL. The application was left unchanged.

Keep the private workstation directory `artifacts/ui-reference-a51913b/` outside Git. It contains the following evidence.

| File | Purpose |
|---|---|
| `query.json` | Original run, frozen encoder and graph IDs, camera 1 at frame 8400, top five candidates, separate rankings, journey, graph and evaluation |
| `reference.dump` and `reference.dump.sha256` | Custom-format PostgreSQL backup and checksum. This covers the database only. Retain the corresponding media, artifacts and model files separately. |
| `restore.txt` | Restored table counts, revision, run identifiers and sampled vector associations |
| `replay.png`, `search.png`, `graph.png` | Original Phase 8 application captures |
| Width-prefixed PNGs | Synthetic design previews at 1440 and 390 pixels |

The backup restored into a temporary PostgreSQL container with networking disabled. Counts matched in all 13 tables, including 5 runs, 1,356 vectors and 736,741 decisions. The migration revision, run/model/graph associations and three sampled vector-to-identity links matched. The temporary container was stopped and removed. The source database was not restored over.

Chrome checks covered the original Phase 8 replay, search, four-entry journey, comparison, topology, faculty reveal and offline playback. The synthetic preview passed both walkthroughs and all 16 screen states at 1440 × 900 and 390 × 900 without horizontal overflow or JavaScript errors. These checks do not replace the two-member live processing rehearsal in the [Phase 8 review](../planning/scout_demo_review.md).
