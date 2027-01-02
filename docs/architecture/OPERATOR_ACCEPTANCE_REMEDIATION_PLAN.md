# U7 operator acceptance and remediation

**Open · projectV3 · 1 January 2027.** U7f browser regression found and corrected a paused-frame capture issue. See [the retest record](#u7f-retest-record) for the remaining timeout investigation and independent checks.

[Master roadmap](FINAL_RELEASE_IMPLEMENTATION_PLAN.md) · [Edit register](../guides/EDIT.md) · [Original browser evidence](../guides/OPERATOR_BROWSER_ACCEPTANCE_REPORT.md) · [Human trial record](../guides/operator_acceptance.md) · [Later product features](../guides/FINAL_PRODUCT_FEATURES.md)

## Evidence and boundaries

Edge on Windows reported 50 passes, 11 partial checks, five failures and one blocked check out of 67. Four failures concern interpretation and one concerns navigation. Six photo and combined searches finished. These checks establish neither model accuracy nor human acceptance. Keep the original report unchanged and record corrections here.

The test used a local build on top of fd449f3. Port 5227 originally mounted the u7-review frontend. The later u7-date package includes additional date checks. Record the actual package manifest hash and current Git changes before retesting. A checkout alone cannot identify the running build. Keep the pending worker warmup, bounded retry and import validation work separate from new patches.

Use the disposable eight-camera Sequence 1 fixture on the existing Windows CPU host with Edge, local services and worker. Each clip spans midnight through six seconds on 30 December 2026 in Asia/Kolkata. Use a disposable longer clip set for active indexing and a separate saved-map fixture for paired exports. No external drive, extra GPU, training or LLM is required for U7a–U7f. Preserve existing sites, originals, indexes, grants and saved reviews. Never collect credentials or raw photos in Git.

Run stages in order. For each, capture a failing example first, record the smallest change and rerun the listed checks. Keep each change independently reversible. Roll back by reverting only that stage on a test branch and restoring the previous matching package, preserving volumes and user work. No schema changes are planned. Record evidence, build, outstanding failures and next task in the master progress log before checking a box.

## U7a · Investigation state and decisions

- [x] **Sol · first stage · EDIT-070 and 076 · DEF-01 and 07.** Preserve paused-frame work and verify decision history.

**Source review.** The original sidebar fallback in `web/archive.tsx` preferred plain Search and filtered out capture and origin workspaces. The paused draft remained mounted. The QA script clicked tile 3 before Reject. In `web/journey-review.tsx` that click accepts an unreviewed candidate. The decision stack stores the prior verdict and layer. Undo restores that verdict or deletes an absent one. Loading a review or evaluating a journey resets history. Saving in place retains it. Returning to Selected matches this sequence.

**Implementation and exit tests**

1. Test same-site tab lookup and explicit new searches separately. Resume the last active investigation, keeping its crop, typed text, time, camera, pending work and playback return target. Keep a separate draft accessible. Respect attachment expiry, removal, site change and logout. Avoid persisting photo bytes or tokens to browser storage.
2. In Edge pause → Find this person → crop → Coverage → sidebar Search. Repeat before and after confirming a person, then use Back and return to playback. Check for duplicate uploads and searches.
3. Unit-test pending, accepted and rejected transitions, Clear and consecutive undos by track ID. Use Preview or Footage to inspect without toggling the tile. Record the verdict immediately before Reject. Check both pending and accepted starting states after Undo, save, reopen and export. Confirm route counts exclude pending and rejected tracks. Make the tile action explicit if ambiguous. Change decision logic only if this controlled test fails.

**Local verification.** Edge reproduced the original switch to plain Search. The updated frontend retained the frame, crop, dates and prompt across tabs and Back/Forward with one detection. The typed draft and paused position survived cancellation. Simulated expiry while hidden cleared the photo. Desktop and 390 px checks verified both prior verdicts, consecutive Undo, Clear, map, PDF download and reopening. Eight Node tests passed.

## U7b · Preserve search meaning

- [x] **Astra · after U7a · EDIT-071, 074, 080 and 081 · DEF-02, 05, 11 and 12a.** Block the reported unsupported constraints before creating an executable plan.

**Source review.** `app/search/constraints.py` recognizes “will go” but misses an intervening subject in P32. `app/search/prompts.py` can resolve two camera IDs without enforcing order or transit time. It also computes exclusions before final unsupported status. P31 proves confusing scope presentation. Persistence into the next query still needs testing.

| Browser cases | Required outcome |
|---|---|
| P32, P37 | Explain unavailable prediction or timed ordering. Block execution. Offer a separately reviewed historical alternative. Preserve valid historical “next” and unordered multi-camera searches. |
| P17, P28 | Ask for a locked reference when appropriate. Explain the name lookup limitation before resolving conflicting dates. Avoid treating “another camera” as a place. |
| P15, P16, P38 versus P11, P12 | Apply consistent appearance requirements for equivalent requests. Preserve requested order, count and camera constraints through clarification. |
| P23 | Ask whether “wite” means white. Never silently discard a possible colour or rewrite arbitrary names. |
| P31 | Show the vehicle limitation without presenting seven cameras as a valid scope. Check the next valid turn with and without explicit exclusions. |
| P41, P42 | Ask for the missing date or propose an editable time window around the timestamp. Require confirmation, handle midnight and show coverage. Explain unsupported actions separately. |

Add parser cases, paraphrases and positive controls. Integration-test initial plans, follow-ups, reviewed scope and submission. Assert blocked plans create no processing jobs. In `web/search-plan.tsx` verify corrected plans retain the original photo and scope. Roll back client and parser together if their interpretation differs.

**Local verification · 1 January 2027.** The baseline failed nine of ten initial regression checks. The updated planner blocks the tested predictions and sequences, including a sequence continued in a second turn. It asks for confirmation of “wite”, explains reference and name limitations, and offers an editable minute around one dated timestamp. The offer is never submitted automatically. English patterns still have finite coverage. Additional examples belong in the regression suite.

The full Python unit run passed 476 tests with five optional model or dependency skips. Eight Node tests and production packaging passed. Edge used a disposable eight-camera engineering site. P32 with a paused-frame photo retained the same reference and eight cameras after editing to a supported description. P42 crossed midnight and was edited to six seconds before review. The browser checks stopped before submission. Server tests checked rejection at the submission guard. Repeat actual retrieval, remaining U7e feedback checks and independent acceptance in U7f.

## U7c · Photo selection

- [x] **Helium High · after U7a–b · EDIT-072–073 · DEF-03–04.**

Multiple detections now require **Use this person**. Cancel preview restores focus to the originating number or box. Cancel crop and Escape restore the selected person or original frame without a new upload. Single detections still select automatically. The expiry timer stays active during cropping.

Edge passed controlled overlap, zero and single detection checks at 1366 and 390 pixels with mouse, touch and keyboard, including focus, removal and simulated idle expiry. On the engineering site, photo-only and combined searches completed after crop cancellation and a Coverage round trip. Both returned 20 results and replayed the same ordered media. Repeat with an uncoached operator in U7f.

## U7d · Registration and recording dates

- [x] **Helium High · after U7c · EDIT-075 and 077 · DEF-06 and 08.**

The first human trial used 30 January 2027 while the server date was 1 January. Two imports rejected all eight videos in about 3.5 seconds each. The corrected December import registered eight and completed 24 stages. The earlier failure was registration, independent of indexing speed.

Setup shows the resolved site date before connection, using the scan response clock when available. The server checks shared, individual and filename starts before creating bindings and checks the end after probing. Each folder shows its latest registration outcome with site time. History lists up to 20 recent attempts per folder plus any older active jobs. Older database rows are retained.

Fixed-clock tests covered 1 January 2027, UTC conversion, mixed selections and a future end. In Edge with a New York browser clock and an Asia/Kolkata site, a future request left sources, cameras, bindings and jobs empty. Correcting the shared date registered eight clips once. A separate partial batch registered seven and retried one, preserving the previous failure under history. Controlled browser responses verified failed, registering, zero searchable and partially searchable displays. The disposable services ran without an indexing worker. Repeat the complete operator journey in U7f.

## U7e · Feedback and responsive layout

- [x] **Local checks · EDIT-078–081 · DEF-09–12.**

At 390 px, Edge showed worker status and last contact as separate terms and values. Checked keyboard focus on pause and resume. Tested healthy storage and simulated disk and site limits, worker availability and paused states without changing live settings.

P41 reached the missing-date question and unsupported running explanation on fresh pages and after P40. Delaying site data reproduced a temporary disabled button with “Waiting for the site to load.” Review became available automatically. The original report did not capture its exact blocker. Verified separate photo and empty-location guidance and controlled one- and two-segment P11 responses.

Edge at 390 × 850 on the same eight-camera Sequence 1 engineering fixture on port 5221. Each column shows median / worst milliseconds since navigation across three runs. Cold means a new browser context. Warm means a second navigation in the same context. Server and disk caches stayed intact. Feedback is the first loading text, API is the archive response end and playable is the first wall video canplay event.

| Build and context | Feedback | API | Playable |
|---|---:|---:|---:|
| Before, cold | 348 / 523 | 811 / 2159 | 1645 / 2732 |
| Before, warm | 159 / 167 | 443 / 620 | 912 / 1167 |
| U7e, cold | 198 / 257 | 491 / 620 | 958 / 1011 |
| U7e, warm | 106 / 179 | 438 / 500 | 743 / 744 |

The first tile starts immediately and later tiles remain staggered. API variability also contributed to the measured difference. Warm feedback had a 12 ms higher worst case. No cache policy changed. Edge recovered from a stalled catalogue and missing media via keyboard retry. Stalled playback reached retry across changing 12-second chunks. After seeking, playing and pausing, the eight clocks differed by at most 25 ms. Repeat on the release target before setting a performance guarantee.

## U7f · Regression and human acceptance

- [ ] **Gemini or Helium High for browser checks, independent human for acceptance · after U7a–e.**

1. Run Python unit and integration checks, web tests and production build. Replay all 46 prompts, six photo/combined trials and 15 workflow rows against one identified package. Compare each prior failure and partial outcome with the report, including Setup, Coverage More filters minute input, photo selection and journey export. Separate planning success from retrieval. Record deferred cases individually.
2. Repeat worker startup, offline retry and active-indexing searches on disposable data. Confirm bounded continuation without duplicate requests. Recheck U3 recovery, U4 invalid and partial ranges, one versus all cameras, saved and unsaved preview options, PNG, PDF and reopen with a published map and without one.
3. Check the five reported viewport sizes. Manually verify actual Edge zoom at 125%, 150% and 200% and save through the native print dialog. Record the saved PDF's readable route, labels, exclusions and map revision. Device emulation and direct download cover separate paths.
4. Use a fresh installation and the [uncoached task](../guides/operator_acceptance.md). Record time, first confusion, help, errors and outcomes. If indexing finishes first, repeat with longer local footage. Keep the assisted trial in the record.
5. Close only after high-impact failures are resolved, every partial or blocked check has a documented disposition, the independent workflow succeeds and affected recovery checks pass. Reopen the owning stage for regressions. Keep independent second-machine I3, D1–D3, I4 and later release gates separate.

### U7f retest record

1 January 2027, Windows CPU, Edge, projectV3 at `fd449f3` plus pending U7 changes. The original `feedback-final` package disabled Find this person on three of six settled pauses. The video was paused at readyState 4, with no seek in progress. React could render before the wall paused the video and miss the subsequent change. The capture hook now clears readiness on play and restores it on a settled pause. All six repeat pauses enabled capture on the rebuilt package.

Use the **accept-fixed** package for the remaining checks. Its manifest SHA-256 is `7264526A0E8FBE3E2FA6357318B3F2B7500FF38133B65BA682883106D8BA9066`. Local logs, exports and private test states are under ignored `artifacts/qa`. Keep accounts, snapshots and footage out of Git. The unchanged backend passed 548 tests with eight skips (two M0 restore cases, worker weights, CLIP weights, two Torch cases, TrackEval and Ultralytics). Nine Node tests passed. The revised package built with TypeScript and Vite.

| Prior workflow | Recheck on accept-fixed |
| --- | --- |
| 1. Access | The restored account authenticated through the API in Edge. Manual first sign-in remains part of the fresh trial. |
| 2. Setup | Added and closed the folder form. An eight-camera future start was blocked. A mixed future batch returned 422 with no bindings or import. A shared corrected start registered eight files once in 3.125 s from Connect. Worker status and last contact appeared separately. No stale failure was present. The earlier failed-row retry remains U7d evidence. |
| 3. Administration | Operators and Access log opened and closed with Escape. |
| 4–5. Cameras | Eight clips decoded. Restart, seek to three seconds on all eight, expand, return and playback dialog worked. This did not repeat the long-recording timing benchmark. |
| 6. Paused frame | Six consecutive play and pause cycles enabled capture. A regression check was added to the longer playback script. The short fixture was exercised separately. |
| 7–8. Coverage and dates | More filters accepted 00:00 and showed the selected minute with eight fully searchable cameras. Equal and reversed endpoints gave distinct errors. Six seconds was fully covered, five minutes partial, and 01:00–01:05 showed no searchable footage with alternative times. |
| 9. Text | See the prompt dispositions below. |
| 10–11. Photo | A numbered selection, crop and return through Coverage retained the selection. Three photo and three combined searches from paused playback completed with one submission each. Results took 2.02–10.33 s after submission. |
| 12. Journey | Lock, evaluate, reject, undo, clear, undo, save, preview and reopen preserved decisions. An unsaved review offered Save and preview. Editing a saved review offered Preview last saved review. Route PNG and PDF downloaded with and without a published map. Revision 2 also produced a separate camera map PNG. Native printing remains open. |
| 13. Camera map | Two revisions survived restore. The second had one connection, with search map use off. The mapped review displayed two stops. On a separate site the fixed build placed two cameras, added a connection, zoomed, switched views, published revision 1 and opened Version history. The downloaded PDFs parsed as three pages with the map and two without. |
| 14. History and storage | Filter, pin, unpin, Saved journeys, cleanup disclosure and sidebar controls worked. No cleanup was executed. The restored site offered Open saved journey. |
| 15. Responsive | No horizontal overflow on seven tabs at 1920×1080, 1366×768, 1280×720, 768×1024 and 390×844. Enter, ArrowDown and Escape returned focus to Navigation menu. Actual browser zoom is separate. |

#### Prompt dispositions

Use the original [46 prompts](../guides/OPERATOR_BROWSER_ACCEPTANCE_REPORT.md) in order. These are planner outcomes and retrieval checks. They do not measure clothing precision or identity accuracy.

| Outcome | Prompt numbers |
| --- | --- |
| Ready and retrieved | 01–03, 05–08, 10–13, 15–16, 22, 34, 38, 43 |
| Ready, plan only | 45, 46 |
| Clarification | 14, 17, 19–21, 23, 25–27, 33, 35, 42, 44 |
| Unsupported | 04, 09, 18, 28–32, 37, 40, 41 |
| Needs approval | 36, 39 |
| Empty input blocked locally | 24 |

P11 scoped one camera and P12 two. P15 and P16 allowed appearance-free browsing. P15 returned five and P38 three in earliest order. P17 directed the operator to Lock person. P23 suggested white for confirmation. P28, P31, P32 and P37 declined name, vehicle, prediction and ordered-travel requests respectively. P41 explicitly rejected unsupported running detection. P42 requested a time window. P46 preserved the clothing description and restricted the follow-up to one camera, latest first. P01 returned seven candidates, P02 zero. Neither count establishes relevance.

#### Recovery and remaining work

- Offline backup took 10.5 s and restore into a separate database took 25 s. Counts matched for eight recordings, 24 feature jobs, two map revisions and three journeys. The restored worker warmed in 15.4 s. A real worker stop returned 503. After restart, Retry review returned 200 on the same request with one submission. Simulated warmup responses continued on the third results call at 1280 and 390 px. Stop waiting halted polling on mobile. An ordinary 503 stopped after one attempt at each width.
- A new site retained pause and resume across navigation. A white-shirt query completed in 2.124 s with one camera ready and returned zero candidates. Both sites eventually completed all 48 feature jobs. The full U3 run and physical restart during that long run remain separate.
- **Open intermittent timeout.** An extra “Show me the latest sightings” request during partial indexing did not produce a successful response within the 90 s browser wait. The worker logged WinError 10060 polling the archive probe during the same interval. Causality is unconfirmed. Reopening the same request returned 200 with zero new submissions. Three repeats after indexing returned 20 sightings each in 1.27–1.42 s.
- On a third site, eight more runs of that prompt during indexing each returned HTTP 200 on a single submission. Seven took 1.60–6.59 s and one took 23.07 s. All 36 readiness probes returned 200. Available physical memory fell to 143,016 KiB in one sample. See local `accept-load.log`, `load-resources.log` and `load-worker.log`. The original timeout remains unexplained. On the next long U3 run, correlate failed or slow results calls with queue pickup, worker polling, API latency and host memory before changing timeouts.
- **Independent trial outstanding.** Use the [operator task](../guides/operator_acceptance.md) on a fresh state. Record help, elapsed time, first confusion and results. Verify real Edge zoom at 125%, 150% and 200% and inspect the native print-to-PDF output for legible labels, exclusions, route and revision. Keep U7f open.
