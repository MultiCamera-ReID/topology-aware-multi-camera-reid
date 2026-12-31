# Match order and possible sightings

U5 local verification, 1 January 2027. See [the release tracker](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#m16-operator-improvements).

## Try it

1. In the isolated Sequence 1 site, search for “A person wearing a white shirt” on 30 December 2026, 00:00–00:05, site time. Try Camera 0 alone and then all eight cameras.
2. Check **Best match first**. Grid and list follow the same API order. The score compares matches within this query. Text and photo use cosine similarity. Combined searches use reciprocal rank fusion, which has a different scale. **Why this result?** separates person detection confidence. Earliest and latest requests retain their time order.
3. Lock a result, review indexed coverage and find further sightings. The numbered grid shows 12 at a time. Inspect a crop, check the footage, then accept or reject it. Only accepted visits join the reference on the reviewed route.
4. Enter a minimum appearance similarity and apply it. The comparison includes the exact cutoff. Use **Review weaker matches** to include lower scores after qualifying ones or **Clear cutoff** to remove the filter. Filtering leaves decisions intact. Save the review before leaving.

## Limits

The server chooses one representative observation per continuous track and keeps up to 120 tracks by visual similarity within the permitted scope. Separate tracks can represent a return visit. The browser filters this snapshot by raw appearance similarity before ordering each group by the server's map-adjusted score and revealing batches. The map cannot move a weaker match into the qualifying group. Timeline views remain chronological.

Older reviews retain their original candidate sets. Start a new review with a narrower scope if the displayed pool omits eligible tracks. No automatic threshold is enabled. At A5, validate each model on labelled same-camera and cross-camera cases, measuring false matches, misses and review volume separately from final evaluation.

## Local results

- Edge at 1366 and 390 pixels tested the five-minute scopes and a 20-minute eight-camera window with partial coverage. Each review returned 120 tracks. Checks covered no qualifying candidates, weaker recovery, three qualifying candidates, loading all batches and saving a decision. A separate API check saved and reloaded 35 decisions in the isolated review.
- In the 20-minute window, all 20 visible scores per mode matched the API in order. Text, photo and combined results represented eight, seven and eight cameras respectively. Repeating each results request preserved the media order. A grouped browser fixture verified grid and list with tied scores and conflicting detector confidence.
- Run `node --test web/*.test.mjs` and `python -m pytest tests/unit -q` from the repository root. Six Node tests and 457 Python tests passed. Five optional Python checks skipped for missing model weights or dependencies. Production web build passed.
- These checks cover ranking and interaction. They do not measure identification accuracy. U6 covers enlarged comparisons, multi-selection and paired map printing.
