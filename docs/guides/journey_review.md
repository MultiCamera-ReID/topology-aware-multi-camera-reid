# Review and print a journey

U6 local verification on 1 January 2027, isolated Sequence 1 site. See [the roadmap](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements).

## Operator walkthrough

1. Search indexed footage and lock a sighting. Review indexed coverage and find further sightings.
2. Compare the locked crop with a numbered crop using hover, keyboard focus or Preview. Choose Footage for a closer look and Back to sightings to return.
3. Click or press Space on each match. Select again to remove it, or undo the last decision. Unselected crops stay undecided. The grid number identifies a track within this review, including after filtering.
4. Check Journey and On camera map. Visit numbers follow recording time and can differ from grid numbers. A visit can precede the reference. Dashed lines infer travel. Grey connections describe the site. An intermediate camera alone provides no evidence of a visit.
5. Save reviewed journey. If saving fails, retain the open draft and retry. Print or export journey previews saved decisions. With pending changes, save and preview or explicitly view the last saved version. Download each PNG separately or use print or PDF for both.

## Map and data boundaries

New evaluations snapshot the search map revision, or the latest published revision when map search is off. Draft maps are excluded. The server filters the network by camera permissions at capture and on read. Viewing it never enables search weighting. Older records without a network snapshot keep their journey diagram. Publish a layout and start a new review for a network overlay. Unplaced cameras stay in the visit list.

## Local evidence

- Edge checked a five-minute eight-camera query, 120 candidates, desktop and 390-pixel layouts, hover, keyboard, Preview, footage return, undo, saving and both PNGs. The first run had no ready worker. Another timed out during model startup. A warmed run passed and a retry of the timed-out request returned 20 results in 7.15 seconds. Cold-start reliability remains open for U7.
- A controlled 30-candidate replay selected numbers 3, 19 and 30 after loading the grid. Three grid actions took 505 ms. Reopening Possible sightings, choosing the row and accepting it for each match took nine actions and 1453 ms. Both kept two choices after undo and a simulated failed save. These automated interaction times exclude loading and human decision time.
- An isolated published map changed from revision 1 to 2. Reopening the saved review preserved revision 1 and the two accepted IDs. Map search stayed off.
- A browser fixture covered A → B → A, a gap, an excluded connecting camera, and missing layout. The exported PDF contained three pages including two map images and coverage. Edge print-to-PDF contained both maps. Physical printing and independent usability testing remain unverified.
- 458 Python unit tests passed with five optional dependency skips. Seven Node tests passed. Production build and targeted Python lint passed. Run `python -m pytest tests/unit -q` and `node --test web/*.test.mjs` for the automated suites.

U7 needs an independent walkthrough, including workspace switching, cold start, recovery and any remaining camera map feedback.
