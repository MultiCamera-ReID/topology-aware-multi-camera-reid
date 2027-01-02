# Sequence 2 rehearsal benchmark

## Scope · 2 January 2027

The approved working set has 21 cameras (0, 2 and 5–23). Camera 24 is missing. See the [input inventory](scout_frames_to_video.md#sequence-2-working-set). Only frames 10500–11959 were mounted. The remaining 10,500 frames per camera stay reserved. The clips total 51 minutes 6 seconds across cameras. They start at the same synthetic site time on 30 December 2026 at 00:17:30 in Asia/Kolkata and end at 00:19:56.

The isolated Windows CPU installation used an i5-13500H, 16 GB RAM and local SSD. Package manifest SHA-256 was `7264526A0E8FBE3E2FA6357318B3F2B7500FF38133B65BA682883106D8BA9066`. The installed appearance descriptor was frozen CLIP-ReID (1280 dimensions). Text used a separate CLIP projection (512 dimensions). No fine-tuning or threshold changes were made during the measurement.

The 60-second recording stability check rejected the first import of newly created files. A fresh scan after the wait took 0.45 seconds. One batch registered 21 of 21 recordings in 22.15 seconds, with no failed items. Edge loaded all 21 playback tiles over six pages of up to four. This does not establish 21 simultaneous streams.

## All 21 rehearsal cameras indexed

Each camera had 146 searchable seconds. All 63 work items completed in 63 attempts. The interval from first start to last finish was 74 minutes 37 seconds, including the pilot pause, searches and other testing. Summed attempt time was 72 minutes 55 seconds. The original worker processed about 0.70 camera-minutes per minute of active work. A sustained 21-camera real-time installation would have to handle 21 camera-minutes per minute. This rehearsal does not validate that capacity.

| Stage | Completed jobs | Summed seconds |
|---|---:|---:|
| Detection and tracking | 21 | 1,452 |
| Appearance | 21 | 1,206 |
| Text | 21 | 1,716 |

After baseline searches the database occupied 45,972,503 bytes including schema, application data and search history. The 3,887 registered crops totalled 17,515,515 bytes. These figures exclude the original video, model weights and database log files. Use a longer ingestion run and subtract an empty-site baseline before projecting retention costs.

## Pilot results

The initial two cameras each had one uncached 146-second segment. The other 19 cameras were paused. Times below come from database attempt timestamps.

| Camera | Tracking | Photo index | Text index | Appearance vectors | Text vectors |
|---|---:|---:|---:|---:|---:|
| 0 | 36.33 s | 66.52 s | 72.48 s | 166 | 353 |
| 2 | 38.50 s | 29.62 s | 32.40 s | 64 | 150 |

Elapsed time from first pickup to last completion was 276.19 seconds for 292 camera-seconds. Raw embeddings occupied 2,210,676 bytes and 503 JPEGs occupied 1,176,500 bytes. The database grew by 5,038,080 bytes including allocation and search activity. Vector bytes are included in the database figure. The highest sampled worker working set was 1.84 GiB. Sampling began during tracking and excludes Docker and the rest of the system.

At that rate, the remaining 19 clips would take about 44 minutes. All 21 full-length files would take about 6 hours 36 minutes. These are projections from two different scene densities on one machine. Measure actual completion before using either for capacity planning.

## Search checks

Each search requested all 21 cameras. The API correctly reported partial coverage. The first white-shirt request returned one candidate in 3.89 seconds while camera 2 was still indexing. With both cameras ready the results were as follows.

| Query | Candidates | Seconds from planning through results |
|---|---:|---:|
| White shirt | 3 | 4.73 |
| Red shirt | 0 | 4.27 |
| Blue jacket | 4 | 3.53 |
| Latest sightings | 20 | 2.30 |
| White shirt repeated | 3 | 4.20 |

**Open relevance defect.** Visual inspection of the three returned white-shirt crops showed one light upper garment and two dark tops against light pavement. The fixed torso region classified 42.2%, 53.5% and 35.9% of its pixels as white. All cleared the 35% area and nine-row checks. The detector crops included background above the people. Keep these examples for a development regression. Compare foreground-aware or multi-frame checks against the current rule on labelled positive and negative examples before changing thresholds. Zero red-shirt results alone cannot establish correct rejection.

## White clothing regression · source candidate

The revised text-only white upper-garment check keeps the original minimum area and row requirements. It also requires either substantial white coverage in the lower centre of the torso or a light patch bounded on both sides in at least half the rows. This permits off-centre shirts while rejecting many strips of pavement. It runs before the result limit and leaves the saved index and similarity scores unchanged.

Offline replay of the three returned crops kept the light garment and rejected both dark tops. Across all 503 JPEG crops in the two pilot media directories, the white check accepted one instead of four. The other five supported colours had identical accept sets. Crop counts include multiple observations per track and differ from search result counts.

In additional rehearsal samples, three off-centre white tops survived, but one partly obscured white top and a pale grey top were filtered out. Background can still fill the centre of a crop. These development checks do not estimate precision or recall. Review false negatives as well as false positives on fresh examples. Keep the running installation as the baseline and repeat the same queries after packaging the candidate.

## Search under load · 2 January 2027

Seven fresh text searches used the installed baseline while the CPU worker continued indexing. Each selected 21 cameras and returned partial coverage. Elapsed seconds include planning, submission and polling through results.

| Prompt | Fully covered cameras | Returned | Seconds |
|---|---:|---:|---:|
| White shirt | 7 | 20 | 13.484 |
| Red shirt | 7 | 14 | 22.797 |
| Blue jacket | 8 | 20 | 12.484 |
| Yellow shirt | 8 | 0 | 18.422 |
| Black jacket | 8 | 20 | 22.109 |
| Green shirt | 8 | 1 | 17.907 |
| White shirt again | 8 | 20 | 10.296 |

Median was 17.907 seconds. A separate eight-camera red-shirt check returned 20 in 16.297 seconds. Coverage changed, so this does not measure an improvement. No individual result list repeated a track ID. People may still occur across multiple tracks.

The two white queries shared the same first five media IDs. Manual colour review found four light tops and one uncertain pale grey top. Two appeared to be coats. The first five red results all had red upper clothing, including a hoodie. A lower-ranked result included a red sign. Yellow has no independently confirmed absence label. These spot checks cannot establish garment accuracy or recall. Offline application of the candidate white filter retained 17 of the first 20 and 16 of the second 20 before any backfill.

### Repeat on the isolated rehearsal site

Use the local worker environment. Live capture creates seven search history entries. Keep outputs private under ignored artifacts. Use a fresh directory per build. Record the build, index and model versions alongside it. Compare only on the same unchanged site and media snapshot.

```powershell
$site = '4c3c08db-809a-4215-b840-c01b5b363a5e'
$tool = 'scripts/evaluation/rehearsal_search.py'
$python = '.\.venv-worker\Scripts\python.exe'
& $python $tool $site artifacts/qa/search-baseline
# After deploying the candidate on the same indexed rehearsal site
& $python $tool $site artifacts/qa/search-candidate --compare artifacts/qa/search-baseline
& $python $tool $site artifacts/qa/search-candidate --offline --labels artifacts/qa/labels.json
```

The label file maps exact prompts to media IDs and each ID to a JSON object such as `{"color": true, "garment": false}`. Judge whether the requested colour and garment are visible separately. Omit uncertain fields. Precision at five requires five explicit judgements per field. Review new media IDs introduced by the candidate. Overlap alone does not establish accuracy.

## Search cost breakdown · 2 January 2027

A read-only probe on the eight-camera request used one stored semantic vector as a fixed workload. It measured the full 768-track shortlist, bypassing early exit. SQL ranking took 1.406 and 0.446 seconds. These are component timings under load. They do not measure text relevance or full request latency.

| Colour | Original JPEG checks, two trials | Warm legacy cache | Simulated precomputed observations | Accepted out of 768 |
|---|---|---|---|---:|
| Yellow | 10.730 s, 12.207 s | 0.015 s | 0.018 s | 0 |
| Red | 9.273 s, 10.927 s | 0.331 s, 0.670 s | 0.508 s | 25 |

Cold legacy cache population during the yellow check took 9.205 seconds. Precomputed hints were injected into in-memory copies of the rows. The running package and database stayed unchanged. The candidate worker stores colour names alongside the observation. Each API process caches at most 8,192 legacy observations. Positive hints still require a readable matching crop. Recheck these measurements after a fresh index and compare actual media IDs.

An additional offline check compared exact crop membership across 773 rehearsal JPEGs for all six colours. Direct candidate checks, legacy caching and precomputed hints agreed on all 4,638 decisions. The accepted counts were 504 black, 23 blue, 0 green, 6 red, 28 white and 0 yellow. This establishes equivalence with the candidate pixel rules only. Generating hints took 9.16 seconds on these existing files during indexing.

A separate live red-shirt baseline with 11 cameras ready took 11.703 seconds. Planning took 2.235 seconds, submission 2.265 seconds and fetching results including polling 7.203 seconds. The worker reported a 222 ms pickup wait. The candidate logs encoding including pickup, text shortlist and crop filtering separately. Do not subtract component timings from unrelated runs. Investigate planning and submission before considering a new vector engine.

## Review and submission under indexing load

The scheduler repeatedly resolved the same mounted root for each camera. In the first trace, resolving candidates accounted for 1.069 seconds of a 1.730 second review. The candidate resolves each distinct configured root once per inspection, then checks up to eight files concurrently in ordered batches of 32. The checks run again on submission and status refresh. No file availability result survives the inspection.

Four paired red-shirt trials on the isolated backend selected the same 21 cameras and rehearsal window. Each trial called the plan and submit handlers inside an outer transaction with rollback. The order alternated. Coverage, work counts, status and index-change flags agreed in every pair. All trials reported partial coverage.

| Pair | Original review (s) | Candidate review (s) | Original submit (s) | Candidate submit (s) |
|---|---:|---:|---:|---:|
| 1 | 1.766 | 0.295 | 2.237 | 0.603 |
| 2 | 1.385 | 0.356 | 12.657 | 0.666 |
| 3 | 11.212 | 0.459 | 20.246 | 0.645 |
| 4 | 2.125 | 0.327 | 26.304 | 0.606 |

The server was under variable load. These timings exclude HTTP, the final durable commit, browser rendering and result retrieval. Repeat through the live UI with fixed coverage before setting performance expectations.

## Garment comparison · development replay

For a simple text-only colour and garment, the candidate worker encodes five same-colour descriptions together. The server compares each shortlisted crop with shirts/T-shirts, jackets/coats and hoodies. A crop stays if its best similarity in the requested group equals or exceeds the strongest competing group and it passes the existing colour check. The original query score determines the order. This is relative evidence, not a calibrated no-match decision. A broader query such as “white top” bypasses the garment comparison.

The table uses the same stored semantic vectors and request scope on each side. Both columns use the revised colour check. Counts are capped at 20. The database comparison took 27–73 ms per query, excluding encoding and JPEG checks.

| Query | Cameras ready | Colour only | With garment comparison |
|---|---:|---:|---:|
| White shirt | 7 | 20 | 4 |
| Red shirt | 7 | 14 | 7 |
| Blue jacket | 8 | 20 | 19 |
| Black jacket | 8 | 20 | 20 |
| Green shirt | 8 | 1 | 1 |
| Yellow shirt | 8 | 0 | 0 |

Visual review found that the filter removed two white coats, a red hoodie and the red-sign example. It also dropped plausible white tops and retained some pinkish shirts. Smaller lists alone do not prove better accuracy. Verify missing matches and independently labelled absent cases before acceptance.

The read-only retrieval replay used locally encoded CLIP text vectors in place of a live worker handoff. All six ordered result lists agreed with the separate shortlist and crop checks. The first exploratory script mismatched vector order. Those measurements were discarded and the corrected run mapped vectors by garment name. The API now checks responses by prompt name. Retest the packaged worker and API together, including old saved reviews.

## Integrated 21-camera comparison

The updated worker, API and web package went live on the rehearsal site after the original seven searches and a database snapshot. Candidate manifest SHA-256 was `5AF3EEA2D168618ABD1AB9AB47673662EB172EBE939FCA0E3EA385BFB7988377`. All three runs used the same 21 cameras, indexed media and 146-second window per camera. They ran after indexing finished. No reserved frames were used.

| Text query | Results before → after | Baseline s | Candidate s | Later repeat s |
|---|---:|---:|---:|---:|
| White shirt | 20 → 8 | 36.047 | 21.750 | 2.016 |
| Red shirt | 20 → 20 | 8.937 | 13.937 | 2.187 |
| Blue jacket | 20 → 20 | 21.265 | 15.359 | 1.469 |
| Yellow shirt | 0 → 0 | 19.188 | 15.000 | 2.796 |
| Black jacket | 20 → 20 | 11.219 | 12.984 | 2.063 |
| Green shirt | 1 → 1 | 41.515 | 15.219 | 1.937 |
| White shirt again | 20 → 8 | 9.110 | 7.985 | 1.672 |
| **Median** | | **19.188** | **15.000** | **2.016** |
| Maximum | | 41.515 | 21.750 | 2.796 |

The first candidate median was 21.8% lower. Red shirt and black jacket were slower. The later warm run had different machine load and no paired warm baseline. Do not attribute its entire improvement to caching. With seven samples the nearest-rank p95 is the maximum. Timings include HTTP planning, submission and result polling and exclude browser rendering and worker startup. The candidate text worker took 54.8 seconds to warm up.

| Median seconds by stage | Baseline | Candidate | Later repeat |
|---|---:|---:|---:|
| Plan | 1.781 | 0.157 | 0.156 |
| Submit | 3.907 | 0.297 | 0.234 |
| Retrieve, including polling | 10.766 | 14.641 | 1.562 |

First-pass retrieval regressed. Candidate logs showed 0.35–0.90 s for the vector shortlist, 1.25–8.53 s for text encoding including pickup and 1.49–11.75 s for filtering. Profile the latter two under controlled load before testing a different vector engine. Host-wide mean CPU was 23.8% then 24.6%, with minimum available memory of 1.3 then 1.2 GiB. These readings include other processes.

### Review and verification

- Candidate runs returned identical ordered media IDs for all seven queries. No list repeated a track ID. Different tracks can still represent one person.
- In a visual spot check, only one original white-shirt top-five result remained in the new top five. Two coat-like results dropped out, but the leading result showed a blue-and-white upper garment against a bright background. Four red-shirt results remained in the first five, including an ambiguous long-sleeved red garment. The top five blue and black jacket results were unchanged. The only green result looked like a sweatshirt. Yellow returned nothing, with no independently verified absence label. This review cannot establish accuracy or recall.
- “White top” returned 20 in 7.719 seconds, with four in common with the eight white-shirt results. A broader prompt changes the ranking and may omit earlier hits.
- Reopened white, red and empty yellow searches from both packages. All six preserved their exact media order. Headless Edge verified the new eight-card view, the empty yellow message and the old 20-card view.
- In a temporary directory the packaged tracking worker processed 12 seconds of camera 0, producing 28 tracks, 120 observations and 61 JPEGs. Every stored colour hint agreed with fresh checks for all six colours. The existing site index stayed intact. Full new-index overhead remains unmeasured.

Use `--offline --full-cameras 21` with the benchmark command above to require the designated interval, complete camera coverage and all seven cases. The local run folders under `artifacts/qa/sequence2-pilot` are `full-base`, `full-candidate` and `full-repeat`.

## Next measurement

Measure first-pass retrieval under comparable load and verify known absent and obscured garments. Run the Day 3 paused-playback, lock, review, map and print workflow on this build. Reserve topology claims for a controlled map-on versus map-off comparison on matched observations.

## Day 3 candidate & workflow verification · 2 January 2027

On an isolated clone (`http://127.0.0.1:5240`, package `artifacts/qa/day3-candidate`) of the 21-camera rehearsal database and `16.7 MB` media store:

1. **Retrieval optimization (`EDIT-082`):** Eliminated duplicate JPEG decodes on legacy cache misses (`app/search/clothing_color.py`), replaced 16-item barrier waves with a 16-worker / 32-deep sliding window (`app/api/archive_search.py`), and added bounded per-encoder prompt caching (`TEXT_VECTORS`, 256 entries) in `scripts/processing/archive_worker.py`.
   - **Cold 21-camera pass (`artifacts/qa/day3/bench-cold`):** `white shirt` `3.875 s` (`21.750 s` before), `red shirt` `2.375 s` (`13.937 s`), `blue jacket` `4.828 s` (`15.359 s`), `yellow shirt` `4.500 s` (`15.000 s`), `black jacket` `2.266 s` (`12.984 s`), `green shirt` `2.703 s` (`15.219 s`), repeat `white shirt` `1.516 s` (`7.985 s`). **Cold median dropped from `15.000 s` to `2.703 s`**; `results_including_polling` ran `1.172–4.219 s` cold (`0.781–1.469 s` warm). *(One warm run hit a transient `10.921 s` planning spike before returning `1.047 s` results.)*
   - **Fresh-index overhead (`cam_0`, `12 s`):** `19.78 s` total tracking + crop hints (`28` tracks, `120` observations, `61` crops = `136,928 B`, `torso_colors_v1` hints = `1,645 B`).
2. **Garment & colour review (`EDIT-083`):** Inspected top-5 `full-candidate` crops visually (`artifacts/qa/day3/labels_day3.json`) and ran `rehearsal_search.py --offline --labels`. `red shirt` achieved `garment P@5 = 0.8` (4 shirts, 1 red hoodie) with `1` cross-track duplicate person; `white shirt` had `colour P@5 = 0.6` (`3/5` white/light tops; `#1` blue-and-white top with tote bag and `#5` light grey sweatshirt failed). Confirmed absent-garment and wider-window reviews continue in Day 4.
3. **End-to-end Day 3 Edge walkthrough (`http://127.0.0.1:5239` & paired topology on `http://127.0.0.1:5240`):**
   - Paused 21-camera wall (`1,328 ms`), `Find this person` (`3,422 ms`, `16` detections), overlap preview (`Use this person`), `Cancel crop`, `Coverage -> Search` photo retention, photo-only (`2,516 ms`, `20` locks) & combined (`4,406 ms`, `20` locks) search, `Lock person` -> `Possible sightings` (`891 ms`, `120 of 1685` tracks), cutoff/undo, `D-02` export guard, PNG (`148,344 B`) & PDF (`98,815 B`) passed with `0` console/page/HTTP errors.
   - **Paired `Map Off` vs. `Map On` (`Camera 23 -> Camera 15`, `[5, 15, 30] s`):** Publishing revision `1` and activating `Use this map for search` cleanly rendered `On camera map`, shifted `Camera 15` track `3b2f5e4d` (`delta = 40 s`, outside `[5, 15, 30] s`) from `0.9330` (`appearance_only`) to `0.9127` (`travel_prior`, `timing_used: true`), and exported a **3-page** PDF (`130,927 B`) plus camera map PNG (`95,879 B`) and route PNG (`150,446 B`).
