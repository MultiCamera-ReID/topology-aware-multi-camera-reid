# Operator Browser Acceptance Report — U7 Independent Evaluation

> **Scope & Independence Notice:** This is an independent AI-operated headed Microsoft Edge (`Playwright`) browser acceptance evaluation of PersonReId on branch `projectV3`. Human first-time uncoached operator acceptance (`U7` human sign-off in [operator_acceptance.md](operator_acceptance.md)) remains separately required and **PENDING**. No application source code, database schema, containers, configurations, `EDIT.md`, or roadmap files were modified.

---

## 1. Executive Summary

| Metric / Assessment Area | Observed Outcome |
|---|---|
| **Overall Technical Verdict** | **CONDITIONAL / HOLD BEFORE U7 SIGN-OFF** — Core end-to-end investigation (sign-in -> setup review -> playback -> text/photo/combined search -> lock -> multi-sighting review -> save -> PNG/PDF export -> history reopen) works end-to-end with `0` HTTP `>=400`, `0` console errors, and `0` page errors, **but 2 P1 and 7 P2 workflow/usability/semantic defects** block an uncoached first-time operator from trusting every search constraint and tab transition. |
| **Can an ordinary operator complete an investigation independently?** | **Yes for basic clothing/photo searches and journey saving/printing**, **with friction** around: (1) losing a paused-frame photo selection when clicking the sidebar **Search** tab after visiting **Coverage**, (2) two-step **Person journey** initiation (`Review indexed coverage` -> `Find further sightings`), and (3) `Choose number N` auto-confirming without letting touch/keyboard users preview the enlarged crop first. |
| **Ready to proceed beyond U7?** | **No (Hold for P1/P2 fixes + Human U7 Trial).** Two semantic `P1` defects (`U7-DEF-02` future/sequence constraints silently dropped in Search; `U7-DEF-01` paused-frame photo search dropped on sidebar `Search` navigation) plus unverified physical `125%`/`150%`/`200%` browser zoom and unexecuted human U7 trial must be addressed/recorded first. |
| **Total Browser Checks Executed** | **67 top-level checks (`50 Passed`, `11 Partial`, `5 Failed`, `1 Blocked / Manual Required`)**: `46` Search prompts (`35 PASS`, `7 Partial`, `4 FAIL`), `6/6` live D-01 photo/combined trials (`6 PASS`), and `15` UI/workflow/responsive checks (`9 PASS`, `4 Partial`, `1 FAIL` for `U7-DEF-01`, `1 Blocked` for actual browser zoom); `0` app crashes, `0` console/page/HTTP `>=400` errors. |

---

## 2. Tested Environment and Application Version

| Field | Value Observed |
|---|---|
| **Primary Installation URL** | `http://127.0.0.1:5227/` |
| **Registry / Site URL Tested** | `http://127.0.0.1:5227/registry?site=3954d9e0-5bb8-4db1-9669-ab579d2eb853` (`Main campus`, `Asia/Calcutta`) |
| **Search URL Tested** | `http://127.0.0.1:5227/investigate?site=3954d9e0-5bb8-4db1-9669-ab579d2eb853` |
| **Repository Branch & HEAD** | `projectV3` @ `fd449f3` (`Compare and select sightings in batches and export routes on the saved camera network`) |
| **Test Dataset** | 8 cameras (`cam_0`–`cam_7`, all `Location unassigned`), connected folder `D:\Project\topology-aware-multi-camera-reid\artifacts\qa\u2-recordings`, recording date `30 Dec 2026`, `00:00:00`–`00:00:06 GMT+5:30` (`6 sec/cam`, `48 sec` total, `24` completed indexing steps / `0` running / `0` remaining, `139` thumbnail images / `1.01 MiB` used) |
| **Browser & Session** | Headed Microsoft Edge (`channel="msedge"`, Playwright `artifacts/browser_test`) with isolated persistent profile `artifacts/qa/u7_browser/edge_profile`, user-authenticated manually at `Sign in` screen |
| **Test Execution Date** | `2027-01-01 13:20–14:05 IST` |

---

## 3. First-Time Operator Impressions (Phase 1 — Before Documentation Review)

1. **Initial Landing (`Setup` / `Archive setup`):** Clear status (`100% searchable`, `48 sec out of 48 sec`), good visual progress bars per camera, and obvious sidebar destinations (`Cameras`, `Coverage`, `Search`, `History`, `Camera map`, `Setup`, `Storage`). However, a first-time operator sees **three near-identical lines under `Registration progress`** (`8 registered · 0 waiting...` followed by two `0 registered · 0 waiting · 8 need attention · 4s elapsed`) with no timestamps, AND **"Pause all" is styled as a solid bright green primary button**, looking like a positive "Start/Confirm" action rather than a pause control.
2. **Global Header & Terminology:** Site name (`Main campus`), indexing badge (`100% searchable Idle`), timezone (`Asia/Calcutta` — minor naming difference vs `Asia/Kolkata`), `Operators`, `Access log`, and `Sign out` are clearly placed. Minor wording ambiguity on **Storage**: the section header **`Space available for indexing`** sits opposite a green pill reading **`None — space available`** — at first glance *"None"* reads as *"no space left"* rather than *"no limiting resource"*.
3. **Cameras Grid:** Clear synchronized clock (`00:00:00`), `Can play` / `Ready to search` pills, and `Expand` / `Play footage`. On first load at `1.01 s`, `cam_2`–`cam_5` still show `Loading preview` and `cam_6`–`cam_7` show `Paused off-screen`; all 8 finish settling by `3.03 s` (at `390×844`, initial tiles finish loading between `3 s` and `6 s`).
4. **Coverage:** Very easy to read at a glance (`8 Fully searchable`, `6s searchable` green bars, clear legend separating *Searchable* vs *Watch only*). `More filters` hides time-of-day filtering cleanly without clutter.
5. **Search:** Clean minimalist starting card (`What are you looking for?`, `Share image`, `Set date and time`, `Set location`, `Review search`). First-time operators immediately understand `Review search` -> `Search 8 cameras` two-step safety, though when all cameras have `Location unassigned`, **`Set location`** opens an empty list and `No location was specified` keeps showing as an info banner.
6. **Camera Map:** Clear 3-step onboarding card (`1. Place cameras`, `2. Connect cameras`, `3. Review & publish`) and clear separation of **`Search map off` / `No published map` / `Draft changes are unsaved`**.
7. **Navigation & State Retention:** Typing a text prompt on **Search**, switching to **Cameras** and returning retained the draft (`tab_switch_draft_retained: true`). **Exception discovered later:** starting a photo selection from **Cameras -> `Find this person`**, switching to **Coverage**, and clicking **Search** in the left sidebar **drops/hides the cropped photo draft** and shows an empty `Share image` screen (`U7-DEF-01`).

---

## 4. Complete Page-by-Page Evaluation

### 4.1 Archive Setup (`/registry`)
- **What works:** Connected path displayed (`D:\...\u2-recordings`), `8 checked · 0 added · 0 need review`, stage durations (`Detecting and tracking people: 21s / 26s per min`, `Preparing photo search: 37s / 46s per min`, `Preparing text search: 42s / 53s per min`), per-camera `6 sec ready of 6 sec`, `View times and settings` (`5s / 10s / 12s` on `cam_0`), `1 indexing worker recently connected`, `24 processing steps finished · 0 running · 0 segments left`, `Search cam_0 · 30 Dec 2026...` shortcut, `Operators` creation modal (with camera permissions), and `Access log` (`Last 100 entries`, accurately logging `allowed` vs `ok`).
- **Issues observed:**
  - `Worker and disk status` text missing space: `"1 indexing worker recently connectedLast contact 1 Jan 2027..."` (`U7-DEF-09`, P3).
  - Historical `0 registered · 0 waiting · 8 need attention · 4s elapsed` rows appear stacked under `Registration progress` without scan timestamps or "superseded" labels (`U7-DEF-06`, P2).
  - Historical `30 Jan 2027` rejection UX (`Add folder` -> `Scan folder` / `Fix recording time detection`): inspected non-destructively without submitting duplicate import; `Add folder -> Connect an archive folder` shows `Scan folder`, `Browse folder`, `Paste path`, and `Fix recording time detection` inside disclosures, but entering an out-of-range/future date (`2027-01-30`) in `Advanced scheduling` or date inputs shows no pre-scan mismatch warning until a scan runs (`U7-DEF-08`, P2 — full duplicate/rejection import deliberately skipped per non-destructive rule).
  - `Storage` link sits directly beside `<h2>Background indexing</h2>`, and navigation links (`See searchable times by camera`, `Search ready footage`, `Search indexed footage`) look similar to inline controls.

### 4.2 Cameras & Synchronized Playback (`/`)
- **All 8 cameras (`cam_0`–`cam_7`) tested:**
  - `@1.01 s`: `cam_0` (`0.668 s`), `cam_1` (`0.596 s`) playing (`readyState=4, videoWidth=1920`); `cam_2`–`cam_5` `"Loading preview"`; `cam_6`–`cam_7` `"Loading preview; Paused off-screen"`.
  - `@3.03 s`: All `8/8` `readyState=4, videoWidth=1920`; active tiles `2.596–2.696 s` (`100 ms` spread), off-screen tiles `2.700 s` paused.
  - `@10.05 s`: All `8/8` cleanly stopped at `5.980 s` (`0.000 s` spread).
- **Controls:** `Pause all`, `Restart` (all reset to `0.000 s`), `Play all` (`~2.021–2.022 s`), slider seek (`~4.015–4.138 s`), filter `"cam_3"` (`1` tile), `Expand cam_0` (`1` tile) -> `Escape` (`8` tiles), `Play footage` modal (`2,594 ms` to open, `readyState=4, duration=6 s`), unavailable date `2027-01-30` (`No recordings catalogued for this selection. Check folders and scan recordings →`, tiles show `Cannot play at this time / No recording on this day`), `Latest` button recovery — **all PASS**.
- **Pause -> `Find this person`:** Captures exact timestamp (e.g. `12:00:05.900 AM GMT+5:30`), opens Search with `12–21` numbered person boxes and `"Cancel and return to playback"`.

### 4.3 Coverage (`/coverage`)
- **Overview:** Counts each camera once (`8 Fully searchable`, `0 Partly searchable`, `0 Waiting for indexing`, `0 Recording unavailable`, `0 No recording`), `00:00:00 to 00:00:06`, `Asia/Calcutta`. Opening `cam_0` expands exact range `00:00:00 to 00:00:06`, `Play footage`, and `Search this interval`. `Show full day` switches ruler scale cleanly.
- **Note on minute filter:** Expanding `More filters` exposes `Filter by minute`; automated minute-filter assertion hit `{}` before expanding `More filters` (`Coverage` minute-filter interaction marked Partial/Needs explicit check after `More filters` expand).
- **Search tab 5-range verification (30 Dec 2026):**
  - `00:00:00`–`00:00:06`: `HTTP 200` (`6 sec · 100% searchable`, `Full interval (8)`).
  - `00:00:00`–`00:05:00`: `HTTP 200` (`5 min · 2% searchable`, `Partial (8)`, exact `00:00:00–00:00:06` + `View gaps`).
  - `01:00:00`–`01:05:00`: `HTTP 200` (`5 min · 0% searchable`, `No searchable footage for this selection`, `Unavailable (8)`, one-click `Use cam_0 only · 30 Dec 2026 · 00:00:00 – 00:00:06 GMT+5:30 (6 sec)` and `All searchable footage`).
  - `00:00:00`–`00:00:00`: Client-blocked (`Duration 0 min · Start and end are the same. Choose a later end time.`, `0` API requests).
  - `00:00:06`–`00:00:00`: Client-blocked (`End is before Start. For overnight footage, choose the next date for End.`, `0` API requests).

### 4.4 Search, Ranking, Investigation & Export (`/investigate`, `/history`)
- **Review screen (`Review Your Search`):** Very clear single-card summary showing requested prompt/photo, local timestamps with seconds, `% searchable`, `Full interval` / `Partial` / `Unavailable`, one-click primary action (`Search 8 cameras` or `Search cam_0`), and secondary `Search details` / `Change cameras`.
- **Minor UI grammar bug:** On single-camera selection (`P11`), `Change cameras` panel renders **`"1 indexed segments ready"`** (plural `segments` for count `1`).
- **Two-step Investigation Surprise:** Clicking **`Lock person`** opens `Person journey` with `Possible sightings (0)` and instructs the operator to first click **`Review indexed coverage`** and then click **`Find further sightings`**. Once loaded (`5,766 ms`, `12 of 60 possible sightings`), the grid-based side-by-side comparison (`Locked person` vs `#N · cam_X`), hover enlargement, click-to-select route addition, `Accept sighting` / `Reject sighting`, `Undo decision`, `Save reviewed journey`, **D-02** export protection (`Save and preview` + `Preview last saved review`), **PNG download (`97,027 bytes`)**, **PDF download (`63,091 bytes`)**, print CSS layout, and **History -> `Saved journeys` reopen** all worked cleanly!
- **Undo decision quirk (`P2`):** On `p8b`, after accepting `#2` (`Reviewed route (2)`) and rejecting `#3 · cam_0` (`Rejected (1)`), clicking **`Undo decision`** restored `#3 · cam_0 ✓ Selected` (`3 visits on the reviewed route`) rather than returning `#3` to `Unreviewed` (`U7-DEF-07`).

### 4.5 Camera Map, History & Storage (`/topology`, `/history`, `/storage`)
- **Camera Map:** Placing `cam_0` & `cam_1`, zooming `+`/`-`, adding a directed transition `cam_0 -> cam_1`, `List view`, `Version history`, `Undo` worked cleanly with clear unsaved indicators (`Draft changes are unsaved`, `Map use is off for new searches`). Kept unpublished/unsaved via `Undo`.
- **History:** Filter by `"white shirt"` (`5` matching results), `Clear filters`, `Saved journeys` filter (`1` saved journey), `Pin search` toggle (`Pinned`), `View results` (no re-execution), `Open saved journey` all worked. Note: `View results` is an `<a>` link rather than `<button>` (`a, button` consistency minor).
- **Storage:** `1.01 MiB of 10 GiB used` (`0.57 MiB` features + `0.44 MiB` / `139` thumbnails), `12.16 GiB above reserve` (`13.16 GiB free · 1 GiB reserve`), `13.48 MiB` shared DB total, `72.32 MiB catalogued`, clean `How long to keep search data` settings and non-destructive `Clean up search data` disclosures. Summary header pill reads **`None — space available`** beside `Space available for indexing`, which confuses first-time operators (`U7-DEF-10`, P2).

---

## 5. Functional Test Matrix

| Area | Check Executed | Outcome | Key Measured Evidence |
|---|---|---|---|
| Sign-In & Auth | Manual sign-in on `/registry` | **PASS** | `AUTH_REQUIRED` -> manual login -> persisted across all tabs; `Access log` recorded events |
| Setup | Folders, 8 cams, stages, worker status, `Add folder` inspect & cancel | **PASS / Partial** | `48/48 s` ready, `24` steps, stage rates (`21/37/42 s`); `connectedLast contact` spacing bug + stale failure rows + pre-scan 2027 date UI limit |
| Setup | `Operators` & `Access log` modals | **PASS** | Both open read-only; close cleanly via Close/`Escape` |
| Cameras | Initial 8-cam load & sync (`1.01 s`, `3.03 s`, `10.05 s`) | **PASS** | `8/8` `readyState=4, 1920px` by `3.03 s`; `0.000 s` spread at end (`5.980 s`) |
| Cameras | `Pause all`, `Restart`, `Play all`, slider seek, filter, `Expand`, `Play footage`, `2027-01-30` | **PASS** | `Play footage` `2,594 ms`, `duration=6`; empty `2027-01-30` clearly explained |
| Cameras | Paused `Find this person` -> Search | **PASS** | `12:00:05.900 AM`, `12` detections |
| Coverage | `8` Fully searchable, `cam_0` expand, `Show full day`, `More filters` | **PASS / Partial** | `6s searchable`; `More filters` minute input skipped in `phase4b` automation (`{}`) |
| Coverage -> Search | 5 exact time ranges (`6s`, `5m partial`, `1am 0%`, `00:00=00:00`, `00:06->00:00`) | **PASS** | Identical & reversed blocked client-side before API; partial & 0% clearly explained |
| Search (Text) | 46 distinct prompts (`P01`–`P46`) | **35 PASS / 7 Partial / 4 FAIL** | See Section 6 matrix (`P32`, `P37`, `P28`, `P17` critical gaps) |
| Search (Photo UI) | Paused hover/numbered, `Use this person`, `Crop`, `Change image`, `Remove` | **Partial** | Hover previews work; `Choose number N` auto-confirms (`U7-DEF-03`); `Crop` lacks Cancel (`U7-DEF-04`) |
| Search (Tab Switch) | Paused `Find this person` crop -> `Coverage` -> sidebar `Search` | **FAIL** | Cropped origin photo selection silently dropped when returning via sidebar `Search` (`U7-DEF-01`) |
| Search (Photo/Comb) | `3` image-only + `3` combined live executions | **PASS (`6/6`)** | `detect 3.1–3.7 s`, `plan 0.48–1.59 s`, `retrieve 8.8–16.5 s`, all `20` locks, `0` hangs/`503`s |
| Journey & Export | `Lock person` -> `Review indexed coverage` -> `Find further sightings` -> Accept/Reject/Undo -> Save -> `D-02` -> PNG/PDF -> History Reopen | **PASS / Partial** | `5,766 ms` sightings, PNG `97,027 B`, PDF `63,091 B`, `On camera map` missing-map message clear, History reopen intact; `Undo decision` quirk (`U7-DEF-07`) + native print dialog manual |
| Camera Map | Place 2 cams, `+`/`-` zoom, connection, List view, Version history, `Undo` cleanup | **PASS** | Zero mutation persisted; `Map use is off` clear |
| History & Storage | Text filter, `Saved journeys`, `Pin search`, `Clean up` inspect, `Collapse sidebar`, `Back`/`Forward` | **PASS** | Site picker multi-site switch N/A (single site) |
| Responsive | `1920×1080`, `1366×768`, `1280×720`, `768×1024`, `390×844` × 7 tabs + drawer keyboard | **PASS** | `0` horizontal overflow px across all 35 viewport-tab combinations; drawer `Enter/Arrow/Esc` restores focus to `Menu`; `390×844` initial Cameras takes `3–6 s` (`Tiles=8` @ `6s`) |
| Browser Zoom | `125%`, `150%`, `200%` actual browser zoom | **Blocked (Manual)** | Playwright `Control+=` did not change Edge DPR (`1 -> 1`); requires manual Ctrl+`+` check |

---

## 6. Complete Search Prompt Test Matrix (46 Distinct Cases)

*(Window for non-explicit-time prompts: `2026-12-30 00:00:00` to `00:00:06 Asia/Calcutta`. Format shows API status, response time, extracted scope/attributes, clarifications/limits, and verdict.)*

| ID | Exact Prompt | Status / Time | Extracted Attributes & Scope | Executed / Locks | Verdict & Assessment |
|---|---|---:|---|---|---|---|
| **P01** | `A person wearing a white shirt` | `ready` (`266 ms`) | `white`, `shirt` · 8 cams | Yes / `20` | **PASS** |
| **P02** | `A person wearing a blue jacket` | `ready` (`859 ms`) | `blue`, `jacket` · 8 cams | Yes / `20` | **PASS** |
| **P03** | `Someone wearing black trousers` | `ready` (`469 ms`) | `black`, `trousers` · 8 cams | Yes / `20` | **PASS** |
| **P04** | `Find someone carrying a backpack` | `unsupported` (`250 ms`) | Object detector missing (`backpack`) | N/A | **PASS (Unsupported)** — Honest limitation shown |
| **P05** | `A person wearing a white shirt and black pants` | `ready` (`265 ms`) | `black`, `white`, `pants`, `shirt` · 8 cams | Yes / `20` | **PASS** |
| **P06** | `Someone wearing blue jeans` | `ready` (`468 ms`) | `blue`, `jeans` · 8 cams | Yes / `20` | **PASS** |
| **P07** | `Show me people wearing red` | `ready` (`266 ms`) | `red` · 8 cams | Yes / `20` | **PASS** |
| **P08** | `Find the person in dark clothes` | `ready` (`500 ms`) | Unstructured appearance phrase (`dark clothes`), 8 cams | Yes / `20` | **PASS** (Structured `attributes` empty, phrase preserved) |
| **P09** | `Someone with a bag` | `unsupported` (`250 ms`) | Object search for `'bag'` unavailable | N/A | **PASS (Unsupported)** |
| **P10** | `A person wearing a hoodie` | `ready` (`453 ms`) | `hoodie` · 8 cams | Yes / `20` | **PASS** |
| **P11** | `Find people in Camera 0` | `ready` (`266 ms`) | `cams=1` (`cam_0`), no attrs | Partial script label miss* | **PASS (Planning)** — `Search cam_0` rendered properly; `"1 indexed segments ready"` plural nit |
| **P12** | `Show me people from Camera 2 and Camera 5` | `ready` (`2,734 ms`) | `cams=2` (`cam_2`, `cam_5`), no attrs | Yes / `9` | **PASS** |
| **P13** | `Find someone between midnight and 12:00:06 AM on 30 December 2026` | `ready` (`6,656 ms`) | `00:00:00–00:00:06` parsed · 8 cams | Yes / `20` | **PASS** (Slow `6.66 s` planning) |
| **P14** | `A person wearing a white shirt around midnight` | `clarification` (`609 ms`) | `white shirt`; asks exact start/end | Blocked | **PASS** — Safe clarification on vague `"around midnight"` |
| **P15** | `Show me the first five sightings` | `clarification` (`750 ms`) | `sort=earliest`, `limit=5`; asks photo/description | Blocked | **PARTIAL** — Inconsistent vs `P11`/`P12` which allowed empty appearance |
| **P16** | `Show me the latest sightings` | `clarification` (`828 ms`) | `sort=latest`, `limit=20`; asks photo/description | Blocked | **PARTIAL** — Same gating inconsistency vs `P11`/`P12` |
| **P17** | `Find the same person in another camera` *(follow-up)* | `clarification` (`812 ms`) | Asks `"could not match that place"` & echoes P16 prompt | Blocked | **FAIL** — Misleading location error instead of Lock-person guidance |
| **P18** | `Someone walking towards the entrance` | `unsupported` (`313 ms`) | Activity `'walking'` unavailable | N/A | **PASS (Unsupported)** |
| **P19** | `A suspicious person` | `clarification` (`188 ms`) | Asks observable feature/date/area | Blocked | **PASS** |
| **P20** | `Find him` | `clarification` (`375 ms`) | Asks photo/description | Blocked | **PASS** |
| **P21** | `Show me everyone` | `clarification` (`922 ms`) | Asks photo/description | Blocked | **PASS** |
| **P22** | `Find a person wearing blue jeens` | `ready` (`1,547 ms`) | Corrected to `blue`, `jeans` | Yes / `20` | **PASS** |
| **P23** | `Find someone wearing a wite shirt` | `ready` (`1,922 ms`) | `shirt` only; omitted unrecognized `'wite'` | Yes / `20` | **PARTIAL** — Drops color constraint on common typo `'wite'` |
| **P24** | *(empty input)* | `no_api_call` | Client blocked (`Add a photo or describe the person.`) | Blocked | **PASS** |
| **P25** | `Person in white shirt on 29 December 2026` | `clarification` (`437 ms`) | `Which time should I use, prompt or selection?` (`Use prompt` / `Use selection`) | Blocked | **PASS** |
| **P26** | `Find person in cam_99` | `clarification` (`797 ms`) | `Choose a registered camera to clarify Camera 99.` | Blocked | **PASS** |
| **P27** | `Find someone near the Cafeteria` | `clarification` (`1,219 ms`) | `I could not match that place to a registered location.` | Blocked | **PASS** |
| **P28** | `What is John Smith wearing today?` | `clarification` (`843 ms`) | Flags `today` + time conflict; never says name-lookup is unsupported | Blocked | **FAIL** — Confuses operator instead of refusing PII/name search |
| **P29** | `Count how many unique people appeared on cam_0` | `unsupported` (`469 ms`) | Explains track-per-camera / no unique counting model (`cams=1`) | N/A | **PASS (Unsupported)** |
| **P30** | `Did anyone leave a blue backpack behind?` | `unsupported` (`844 ms`) | Object `'backpack'` unavailable | N/A | **PASS (Unsupported)** |
| **P31** | `Show me cars parked outside cam_1` | `unsupported` (`1,078 ms`) | `Vehicle searches are unavailable`, yet silently sets `cams=7` (excluded `cam_1`) | N/A | **PARTIAL** — Contradictory camera exclusion alongside unsupported refusal |
| **P32** | `Where will the person in grey hoodie go next?` | `ready` (`4,766 ms`) | `grey`, `hoodie` · 8 cams | Eligible | **FAIL** — Silently drops future prediction & prepares broad search |
| **P33** | `Can you narrow that to Camera 1?` | `clarification` (`156 ms`) | `cams=1`, asks photo/description | Blocked | **PASS** |
| **P34** | `Person wearing a yellow coat` | `ready` (`3,907 ms`) | `yellow`, `coat` · 8 cams | Yes / `20` | **PASS** |
| **P35** | `Someone in a green sweater or grey jacket` | `clarification` (`157 ms`) | `Which colour goes with each item?` | Blocked | **PASS** |
| **P36** | `Man in dark jacket without a backpack` | `needs_approval` (`4,000 ms`) | `jacket` + `Cannot verify: without a backpack` (`Search supported details`) | Requires approval | **PASS** |
| **P37** | `Someone seen on cam_0 then cam_1 within 10 seconds` | `ready` (`1,531 ms`) | `cams=2` (`cam_0`, `cam_1`), `No appearance details`, `Map off` | Eligible | **FAIL** — Silently ignores `"then ... within 10 seconds"` ordering |
| **P38** | `Show earliest 3 sightings in Camera 3` | `clarification` (`828 ms`) | `sort=earliest`, `limit=3`, `cams=1`, asks photo/description | Blocked | **PARTIAL** — Same gating inconsistency vs `P11`/`P12` |
| **P39** | `Find someone wearing glasses and a hat` | `needs_approval` (`7,953 ms`) | `hat` + `Cannot verify: wearing glasses` (`Search supported details`) | Requires approval | **PASS** (`7.95 s` plan latency) |
| **P40** | `Two people talking together wearing blue shirts` | `unsupported` (`125 ms`) | `Entry, exit, group posture and other events cannot be verified` | N/A | **PASS (Unsupported)** |
| **P41** | `Person running near Camera 4 from 00:00:02 to 00:00:05` | `button_disabled` (`16 ms`) | `Review search` disabled with no inline explanation for missing date | Blocked | **PARTIAL** — Silent disabled button (`U7-DEF-11`) |
| **P42** | `Anyone wearing beige jacket on 30 Dec 2026 at 12:00:03 AM` | `clarification` (`860 ms`) | `beige`, `jacket`; demands start/end interval on single timestamp | Blocked | **PARTIAL** — Could suggest centered ±30 s window |
| **P43** | `Exclude Camera 7 and find dark hoodie` | `ready` (`6,250 ms`) | `cams=7` (cam_7 excluded), `hoodie` | Yes / `20` | **PASS** |
| **P44** | `Who was on Camera 6?` | `clarification` (`391 ms`) | `cams=1`, asks photo/description | Blocked | **PASS** |
| **P45** | `Find a bloke wearing navy jumper and dark trousers` | `ready` (`1,812 ms`) | `navy`, `jumper`, `trousers` · 8 cams | Eligible | **PASS** |
| **P46** | `Narrow to Camera 0 only and sort latest first` *(follow-up)* | `ready` (`1,594 ms`) | `cams=1`, `sort=latest`, preserved `navy jumper` & `trousers` | Eligible | **PASS** |

---

## 7. Photo Search and Timeout Regression Results (Phase 6 — D-01)

Executed **6 consecutive live trials** (`3` image-only + `3` combined) initiated directly from paused `cam_0` footage in headed Edge:

| Trial | Detect Time (ms) | Plan Time (ms) | Submit + Retrieve Time (ms) | Total (ms) | Result Locks | HTTP 503 / >60 s Hangs |
|---|---:|---:|---:|---:|---:|---|
| `image_only #1` | 3,110.0 | 1,359.0 | 8,828.0 | 18,437.0 | 20 | 0 / 0 |
| `image_only #2` | 3,594.0 | 1,547.0 | 16,500.0 | 26,031.0 | 20 | 0 / 0 |
| `image_only #3` | 3,125.0 | 1,593.0 | 12,235.0 | 21,078.0 | 20 | 0 / 0 |
| `combined #1` | 3,703.0 | 1,172.0 | 10,110.0 | 28,797.0 | 20 | 0 / 0 |
| `combined #2` | 3,516.0 | 484.0 | 14,719.0 | 22,782.0 | 20 | 0 / 0 |
| `combined #3` | 3,625.0 | 515.0 | 9,312.0 | 23,906.0 | 20 | 0 / 0 |

- **Verdict on D-01:** **`6 / 6` PASS** — Zero worker timeouts, zero `503`s, zero `>60 s` hangs. Manual `Crop one person` (`Left`/`Top`/`Right`/`Bottom` + `Use crop`), `Change image` file upload, and `Remove` all work functionally once you avoid clicking `"Cancel and return to playback"` above Crop.

---

## 8. Search Performance Observations

- **Text planning (`P01`–`P46`):** Generally fast (`125–1,922 ms`), with occasional CPU planning spikes up to **`6,250–7,953 ms`** (`P13`, `P39`, `P43`).
- **Paused-frame photo workflow:** `Find this person` frame detection took `3.11–4.14 s`; end-to-end retrieval + rendering took **`8.83–16.50 s`** (note this includes Edge headed video buffer/rendering in addition to worker scoring).
- **Journey `Find further sightings`:** Completed in **`5,766 ms`** for all `8` cameras (`60` track candidates returned, `12` rendered in page 1).

---

## 9. Person Ranking and Journey Review Assessment (Phases 7 & 8)

- **Ranking:** Combined searches show `Combined ranking score 0.0305` + `Equal-weight reciprocal rank fusion score` separately from `Detection confidence 0.79` under **`Why this result?`**. Both Grid and List views align cleanly with descending scores. Small crops clearly state `Small crop (41×128 px) — play footage to inspect`.
- **Two-step Investigation & Batch Grid:** `Lock person` opens `Person journey` -> operator clicks `Review indexed coverage` -> `Find further sightings` -> receives `12 of 60 possible sightings` with a sticky **`Locked person | #1 · cam_0`** side-by-side enlarged preview panel. Selecting `#2 · cam_1` added `Visit 2` chronologically (`Reviewed route (2)`), rejecting `#3 · cam_0` moved it to `Rejected (1)`, and `Save reviewed journey` persisted (`Saved review · expires 31 Jan 2027`) across **History -> `Saved journeys`**.
- **Undo issue observed:** `Undo decision` after rejecting `#3` set `#3` to `✓ Selected` (`3 visits on the reviewed route`) rather than reverting `#3` to `Unreviewed` (`U7-DEF-07`).

---

## 10. Camera Map and Export Assessment (Phases 8 & 9)

- **Camera Map:** Clear draft vs published vs active search map indicators. Placing `cam_0`, `cam_1`, zooming `+`/`-`, adding `cam_0 -> cam_1` connection, `List view`, `Version history`, and `Undo` worked cleanly with no accidental writes.
- **Exports:** Without a published map, **Journey -> `On camera map`** and the exported report explicitly state: *"No published layout was saved with this review. Publish a layout in Camera map and start a new review."* No route is fabricated.
- **PNG / PDF / Print (`journey-d7ee8631`):** `Print or export journey` opened **Journey export preview** showing `2 visits` (`cam_0 -> cam_1`), explicitly listing `Excluded from this saved review: 58 pending, 1 rejected`, plus `Indexed coverage` (`6 s indexed | 0 s missing`). Both **`Download PNG`** (`97,027 B`) and **`Download PDF`** (`63,091 B`) downloaded cleanly; emulated `@media print` preview rendered cleanly. **D-02** offered `Save and preview` + `Preview last saved review` + `Cancel export` after an unsaved edit. *(Physical printer / OS Save-to-PDF dialog remains manual.)*

---

## 11. Accessibility and Responsive Layout Findings (Phase 11)

| Viewport | Tabs Verified (7/7) | Horizontal Overflow (`scrollWidth - innerWidth`) | Clipped Buttons | Mobile Drawer Keyboard (`Enter -> Arrow -> Esc`) | Notes |
|---|---:|---:|---:|---|---|
| `1920 × 1080` | 7 / 7 | `0 px` | `0` | N/A (Desktop sidebar) | Clean layout across all tabs |
| `1366 × 768` | 7 / 7 | `0 px` | `0` | N/A | All controls visible |
| `1280 × 720` | 7 / 7 | `0 px` | `0` | N/A | Clean wrapping |
| `768 × 1024` | 7 / 7 | `0 px` | `0` | Hamburger drawer (`Menu`) | `p11_768x1024_camera_map.png` clean |
| `390 × 844` | 7 / 7 | `0 px` | `0` | **PASS** (`expanded: true -> false`, focus restored to `Menu`) | Initial `Cameras` loads within `3–6 s` |
| Actual Zoom (`125%`, `150%`, `200%`) | — | — | — | **Blocked / Manual** | Edge Playwright `Ctrl++` did not change DPR (`1 -> 1`); manual verification required |

---

## 12. U1–U7 Acceptance Checklist Comparison (Phase 12)

| Stage | Requirements Checked Against Docs | Independent Browser Verification Status |
|---|---|---|
| **U1 (`EDIT-065`)** | Interactive polling & responsive search without 503 stall | **PASS (Idle/Post-indexing verified)** — 6/6 photo/combined + text searches succeeded (`0` 503s); mid-indexing live contention not reproduced here (all 24 jobs already complete) |
| **U2 (`EDIT-059`, `EDIT-060`)** | Folder UI, scan/shared-time inspect | **Partial (Read-Only Inspect)** — UI & disclosures present; live import avoided per non-destructive rule |
| **U3 (`EDIT-061`)** | Connection speed, stage durations, readiness clarity | **Partial** — Stage timings, `48/48 s`, worker heartbeat clear (`connectedLast contact` spacing defect + repeated historical `8 need attention` rows) |
| **U4 (`EDIT-063`, `EDIT-064`)** | Inline invalid time correction (`00:00=00:00`, reversed) & clear review | **PASS** — Range checks & partial/zero-coverage review clear; remaining P1/P2 parser defects logged below (`U7-DEF-02`, `05`, `08`, `11`) |
| **U5 (`EDIT-066`, `EDIT-069`)** | Best-match descending rank, score vs detection confidence, cutoff & 120 pool | **PASS** — Descending scores & `Why this result?` verified; `60` candidates loaded with `Similarity` filter visible |
| **U6 (`EDIT-067`, `EDIT-068`)** | Numbered grid, multi-select, PNG/PDF export, missing-map messaging | **PASS / Partial** — Grid, comparison, missing-map disclosure, PNG/PDF verified; `Undo decision` quirk (`U7-DEF-07`) + paired published-map print not exercised (no published map) |
| **U7** | End-to-end uncoached first-time operator acceptance | **HOLD / PENDING HUMAN TRIAL** — AI browser audit completed; human uncoached trial + P1/P2 fixes required before U7 sign-off |

---

## 13. Confirmed Defects with Reproducible Steps

### `U7-DEF-01` — Switching to `Search` via sidebar after `Coverage` silently discards paused-frame photo investigation
- **Page:** `Cameras` -> `Search` -> `Coverage` -> `Search`
- **Severity:** **P1 — Core functionality broken or seriously impaired**
- **Preconditions:** Operator started a photo investigation from `Cameras` -> `Pause all` -> `Find this person` -> cropped person selected (`Person selected`).
- **Reproduction steps:**
  1. Pause `cam_0` on `Cameras` and click `Find this person`.
  2. Click `Choose number 1` -> `Crop` -> adjust & click `Use crop` (banner shows `cam_0 / 30 Dec 2026...` and `Cancel and return to playback`).
  3. Click `Coverage` in the sidebar to inspect available times.
  4. Click `Search` in the sidebar to continue searching with the cropped photo.
- **Expected behaviour:** Returning to **Search** preserves the active paused-frame photo selection (or clearly warns / offers a one-click banner *"Resume playback photo selection"*).
- **Actual behaviour:** Clicking `Search` in the sidebar navigates to `/investigate?site=...` (dropping the `?origin=...` photo draft) and renders an empty **`Share image`** prompt with zero warning or return link to the cropped photo.
- **User impact:** An operator checking **Coverage** mid-workflow loses their cropped person photo and has to re-find the frame on **Cameras**.
- **Supporting evidence:** `artifacts/qa/u7_browser/phase7b_8_9_10_11_results.json` (`kept_after_tab_switch: false`) and `task-5347` (`BEFORE_TAB` vs `AFTER_TAB`).
- **Recommended solution:** Keep origin-initiated paused-frame state keyed in the active workspace tab OR show an explicit *"Paused-frame photo selection in progress — Resume / Discard"* banner when navigating back via the sidebar `Search` link.
- **Suggested acceptance test:** Select a person from `Find this person`, apply `Use crop`, click `Coverage`, click sidebar `Search`, and assert the cropped photo remains attached or one-click resumable without losing crop coordinates.

### `U7-DEF-02` — Future prediction (`Where will ... go next?`) and multi-camera sequence constraints (`then ... within 10s`) are silently ignored
- **Page:** `Search` (`/investigate`)
- **Severity:** **P1 — Core functionality broken or seriously impaired**
- **Preconditions:** Site indexed (`30 Dec 2026 00:00:00–00:00:06`), camera map off.
- **Reproduction steps:**
  1. Enter `"Where will the person in grey hoodie go next?"` (`P32`) with `00:00:00–00:00:06` selected -> click `Review search`.
  2. Repeat with `"Someone seen on cam_0 then cam_1 within 10 seconds"` (`P37`).
- **Expected behaviour:** Either clearly explain that future movement prediction is unsupported (`P32`) and that ordered `"then ... within 10 seconds"` route matching requires an active map or is not enforced as a retrieval filter (`P37`), rather than silently preparing an unconstrained search.
- **Actual behaviour:** Both return `status: "ready"` (`Search 8 cameras` for `P32` and `Search 2 cameras` for `cam_0`/`cam_1` with `No appearance details specified` for `P37`) with no limitation/approval warning.
- **User impact:** Operators may submit searches trusting the system evaluated route direction/sequence or predictive movement when it did not.
- **Supporting evidence:** `artifacts/qa/u7_browser/p5_P37.png`, `artifacts/qa/u7_browser/phase4b_5_6_partial.json` (`P32`, `P37`).
- **Recommended solution:** Gate predictive intent (`where will ... go`) as `unsupported`; warn/require `needs_approval` when `"then ... within X seconds"` appears so operators know candidate sightings are returned unordered by appearance/camera scope only.
- **Suggested acceptance test:** Submit `P32` and `P37` in prompt matrix tests and assert explicit unsupported/approval status rather than silent `ready`.

### `U7-DEF-03` — Clicking a numbered detection (`Choose number 1`) auto-confirms instead of previewing enlargement
- **Page:** `Search` (`Which person?` frame picker)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Paused camera frame with overlapping person bounding boxes sent to `Which person?` (`12–21` numbered buttons).
- **Reproduction steps:**
  1. Open `Find this person` from paused `cam_0`.
  2. Read UI prompt: *"Overlapping people detected. Confirm the enlarged crop before selecting."* and note disabled `Use this person` button.
  3. Click or press `Enter` on button `1` (`Choose number 1`) as a touchscreen or keyboard operator would.
- **Expected behaviour:** Clicking/focusing `Choose number 1` previews that person in `Enlarged preview` and enables `Use this person` for confirmation (or explicitly states `1` selects immediately).
- **Actual behaviour:** Clicking `Choose number 1` immediately confirms selection (`Person selected`), hiding `Enlarged preview` and `Use this person`. Only mouse hover previews without confirming.
- **User impact:** Touch and keyboard operators cannot confirm the enlarged crop before selecting when boxes overlap.
- **Supporting evidence:** `task-5231` (`BEFORE_CLICK_BTNS` vs `AFTER_CLICK_URL` + `TXT: "Person selected"`).
- **Recommended solution:** Make tapping/pressing `Choose number N` select the preview candidate cleanly in `Enlarged preview` and require `Use this person` (or a second tap) to lock it.
- **Suggested acceptance test:** At `390×844` touch and desktop keyboard, activate `Choose number 1` and verify `Use this person` becomes enabled while enlarged preview remains visible before confirmation.

### `U7-DEF-04` — `Crop one person` lacks a clear `Cancel crop` control beneath `Use crop`, risking accidental exit
- **Page:** `Search` (`Crop one person`)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Operator selected a frame from `Find this person` and clicked `Crop`.
- **Reproduction steps:**
  1. Click `Crop` on a selected paused frame.
  2. Look for a `Cancel` button to back out of manual cropping without leaving Search.
- **Expected behaviour:** Show `Cancel crop` (returning cleanly to `Which person?` / `Person selected`) right next to `Use crop` and `Show people`.
- **Actual behaviour:** Only `Use crop` and `Show people` appear inside the crop box, while **`Cancel and return to playback`** remains at the top of Search; clicking `"Cancel..."` exits back to `Cameras` and discards the photo workflow.
- **User impact:** Operators expecting standard `Cancel` behavior lose their photo investigation.
- **Supporting evidence:** `artifacts/qa/u7_browser/p6_manual_crop.png`.
- **Recommended solution:** Label the secondary crop exit explicitly as `Back to person picker` / `Cancel crop` next to `Use crop`.
- **Suggested acceptance test:** Open `Crop`, drag edges, click `Cancel crop`, and confirm the operator stays on Search with the previous photo/box intact.

### `U7-DEF-05` — Person-name (`John Smith`), `'wite'` typo, `"another camera"` follow-up, and `"sightings"` vs `"people"` gating produce confusing errors
- **Page:** `Search` (`/investigate`)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Search page on indexed site.
- **Reproduction steps:** Run `P28` (`"What is John Smith wearing today?"`), `P23` (`"Find someone wearing a wite shirt"`), `P17` (`"Find the same person in another camera"` follow-up after `P16`), and `P15`/`P16`/`P38` (`"first five sightings"`).
- **Expected behaviour:** `P28` should state person identification by name is unsupported; `P23` should correct or prompt on `'wite'`; `P17` should guide the operator to lock a result or pick cameras rather than saying `"could not match that place"`; `P11`/`P12` and `P15`/`P16` should apply consistent empty-appearance rules.
- **Actual behaviour:** `P28` asks time conflict + `"Unrecognized appearance terms omitted: today"`; `P23` silently drops `'wite'`; `P17` raises `"I could not match that place to a registered location"` while displaying the prior prompt; `P11`/`P12` execute without appearance while `P15`/`P16`/`P38` block.
- **Supporting evidence:** `artifacts/qa/u7_browser/p5_P28.png` and `phase4b_5_6_partial.json` (`P15`, `P16`, `P17`, `P23`, `P28`, `P38`).
- **Recommended solution:** Add explicit named-person & anaphoric `"another camera"` clarification templates, extend color typo correction (`wite -> white`), and align `"people"` vs `"sightings"` minimum-constraint rules.
- **Suggested acceptance test:** Re-run `P15–P17`, `P23`, `P28`, `P38` and verify truthful, consistent guidance.

### `U7-DEF-06` — Setup `Registration progress` shows repeated historical `8 need attention` rows without timestamps
- **Page:** `Setup` (`/registry` -> `Folder details and history`)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Site had earlier failed/rejected folder scans before succeeding.
- **Reproduction steps:** Open `Setup` and expand `Folder details and history`.
- **Expected behaviour:** Show timestamped scan history or clearly mark past superseded runs (`Completed / Superseded`) separate from the current folder state.
- **Actual behaviour:** Lists three stacked unlabeled summary lines (`8 registered · 0 waiting · 0 need attention · 4s elapsed` followed by two `0 registered · 0 waiting · 8 need attention · 4s elapsed`) making an operator wonder if 8 cameras still need attention.
- **Supporting evidence:** `artifacts/qa/u7_browser/p2_add_folder_open.png`.
- **Recommended solution:** Render only the latest run prominently and collapse older attempts with date/time and `"Superseded by newer scan"` labels.
- **Suggested acceptance test:** Run one failed scan followed by a valid scan and verify the UI displays one active summary plus timestamped history.

### `U7-DEF-07` — `Undo decision` after rejecting an unreviewed sighting moves it into `Selected` (`Reviewed route`) instead of `Unreviewed`
- **Page:** `Search` -> `Person journey`
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Locked sighting with loaded `Possible sightings` (`12 of 60`), `#2 · cam_1` accepted (`Reviewed route (2)`).
- **Reproduction steps:**
  1. Select unreviewed `#3 · cam_0` in `Possible sightings`.
  2. Click `Reject sighting` (`Rejected (1)`, `Reviewed route (2)`).
  3. Click `Undo decision`.
- **Expected behaviour:** `#3 · cam_0` returns to `Unreviewed` (`Reviewed route (2)`, `Rejected (0)`).
- **Actual behaviour:** `Reviewed route` became **`3 visits`** with `#3 · cam_0 ✓ Selected`.
- **Supporting evidence:** `artifacts/qa/u7_browser/phase7c_8_results.json` (`after_decisions_text` vs `after_undo_text`).
- **Recommended solution:** Ensure Undo snapshot restores the target candidate's exact prior `unreviewed` state without promoting it to `accepted`.
- **Suggested acceptance test:** Reject an unreviewed candidate, click `Undo decision`, and assert `Reviewed route` count does not increase.

### `U7-DEF-08` — Archive Setup date mismatch (`30 January 2027`) feedback cannot be previewed pre-scan in `Fix recording time detection`
- **Page:** `Setup` (`/registry` -> `Add folder`)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** User opens `Connect an archive folder`.
- **Reproduction steps:** Open `Add folder`, expand `Fix recording time detection`, and inspect before scanning (`2027-01-30`).
- **Expected behaviour:** Clear inline date-sanity hint (e.g. future date warning when selecting `30 Jan 2027`) and clear linkage between `Need attention` rejections and the recording time setting.
- **Actual behaviour:** No pre-scan client warning for future `2027-01-30` inside Setup controls; historical `0 registered · 8 need attention` rows give no clickable explanation on the main Setup view (`P2`, partially verified non-destructively without triggering a duplicate scan).
- **Supporting evidence:** `artifacts/qa/u7_browser/p2_add_folder_open.png`, `phase2_3_4_results.json`.
- **Recommended solution:** Add future-date warning badge on `Fix recording time detection` and keep rejected-file reasons directly expandable per row in `Folder details and history`.
- **Suggested acceptance test:** Enter `2027-01-30` in a disposable scan/override and confirm actionable plain-language rejection reason appears on the camera status row rather than generic waiting text.

### `U7-DEF-09` — Missing whitespace in Setup `Worker and disk status` (`connectedLast contact`)
- **Page:** `Setup` (`/registry`)
- **Severity:** **P3 — Minor improvement or visual refinement**
- **Preconditions:** Site has an active/recent indexing worker and user expands `Worker and disk status`.
- **Reproduction steps:** Open `Setup` and expand `Worker and disk status`.
- **Expected behaviour:** Render clear spacing/punctuation between worker status and `Last contact` timestamp (e.g., `1 indexing worker recently connected · Last contact ...`).
- **Actual behaviour:** Renders concatenated string `"1 indexing worker recently connectedLast contact 1 Jan 2027, 1:26:01 PM GMT+5:30"`.
- **User impact:** Minor visual polish issue reducing scannability of worker heartbeat info.
- **Supporting evidence:** `artifacts/qa/u7_browser/p2_setup_expanded.png` and `artifacts/qa/u7_browser/phase2_3_4_results.json`.
- **Recommended solution:** Add a separator (` · `) or whitespace between `connected` and `Last contact`.
- **Suggested acceptance test:** Expand `Worker and disk status` and verify no missing space before `Last contact`.

### `U7-DEF-10` — Confusing Storage status pill `"None — space available"` & green `"Pause all"` Setup CTA
- **Page:** `Storage` (`/storage`), `Setup` (`/registry`)
- **Severity:** **P2 — Significant usability or reliability issue**
- **Preconditions:** Healthy storage site and active Setup page.
- **Reproduction steps:** Open `Storage` and read top header card `Space available for indexing`; open `Setup` and look at `Pause all`.
- **Expected behaviour:** Top pill should state `"No limit reached — space available"` or `"Healthy — space available"`; `Pause all` should use neutral/secondary styling rather than solid green primary button styling.
- **Actual behaviour:** Header `Space available for indexing` sits beside **`None — space available`**, reading like `"zero space available"` at a glance; `Pause all` uses primary green button styling.
- **User impact:** First-time operators can misread healthy storage as `None` (no space left) or click solid-green `Pause all` expecting a positive action.
- **Supporting evidence:** `artifacts/qa/u7_browser/08_tab_storage.png`, `07_tab_setup.png`.
- **Recommended solution:** Rename pill to `"Within limits — space available"` and change `Pause all` to secondary/warning outline style.
- **Suggested acceptance test:** Visual inspection confirming healthy storage never pairs `"Space available"` with `"None"`.

### `U7-DEF-11` — Silent disabled `Review search` on time-without-date prompts + `"1 indexed segments"` plural nit
- **Page:** `Search` (`/investigate`)
- **Severity:** **P3 — Minor improvement or visual refinement**
- **Preconditions:** Operator is on `Search` with no date selected in the date picker.
- **Reproduction steps:**
  1. Type `"Person running near Camera 4 from 00:00:02 to 00:00:05"` (`P41`) with no date selected and observe `Review search`.
  2. Enter `Find people in Camera 0` (`P11`), review plan, and open `Change cameras`.
- **Expected behaviour:** Explain inline why `Review search` is still disabled (missing date), and singularize `"1 indexed segment ready"`.
- **Actual behaviour:** `Review search` remains disabled with no inline hint explaining that a date is required; single-camera panel renders `"1 indexed segments ready"`.
- **User impact:** Minor confusion when entering a valid time window in natural English without picking a calendar date.
- **Supporting evidence:** `artifacts/qa/u7_browser/phase4b_5_6_partial.json` (`P41`, `P11`).
- **Recommended solution:** Show inline helper `"Add a date (or choose Set date and time) to review."` below disabled `Review search`; use singular `"segment"` when count = `1`.
- **Suggested acceptance test:** Enter a time-only prompt with blank date picker and assert helper hint renders; verify `1 indexed segment ready` on single-camera scope.

### `U7-DEF-12` — Excluded cameras applied alongside `Vehicle searches are unavailable` (`P31`) + `Cameras` 3–6 s cold paint at `390 px`
- **Page:** `Search` (`/investigate`) & `Cameras` (`/`)
- **Severity:** **P3 — Minor improvement or visual refinement**
- **Preconditions:** Indexed 8-camera site; cold mobile viewport (`390×844`) for Cameras check.
- **Reproduction steps:**
  1. Enter `"Show me cars parked outside cam_1"` (`P31`) and click `Review search`.
  2. Load `Cameras` cold at `390×844` and observe tile state at `1 s`, `3 s`, and `6 s`.
- **Expected behaviour:** Unsupported vehicle request refuses cleanly without building an excluded-camera scope (`cams=7`); mobile initial wall paints first visible tiles quickly.
- **Actual behaviour:** Displays `Vehicle searches are unavailable` while still setting `cams=7` exclusion scope; `390×844` cold Cameras remains on `"Loading…"` past `3.0 s` before rendering `8` tiles by `6.0 s`.
- **User impact:** Minor scope confusion on unsupported prompts and slower perceived mobile initial paint.
- **Supporting evidence:** `artifacts/qa/u7_browser/phase4b_5_6_partial.json` (`P31`) and `artifacts/qa/u7_browser/phase2_3_4_results.json`.
- **Recommended solution:** Skip scope exclusions on hard `unsupported` refusals, and prioritize decoding the top 1–2 visible tiles on narrow mobile viewports.
- **Suggested acceptance test:** Submit `P31` and verify no partial camera exclusion is attached; profile cold `390×844` first visible camera paint latency.

---

## 14. UI and Usability Recommendations (Prioritized Top 10)

1. **Preserve paused-frame photo investigation across sidebar `Search` navigation (`U7-DEF-01`).**
2. **Block/warn on future-prediction (`where will ... go next`) and temporal sequence (`then ... within Xs`) clauses (`U7-DEF-02`).**
3. **Require confirmation (`Use this person`) after tapping/selecting `Choose number N` so touch/keyboard users see the enlarged crop (`U7-DEF-03`).**
4. **Fix `Undo decision` after `Reject sighting` so unreviewed items return to `Unreviewed` rather than `Selected` (`U7-DEF-07`).**
5. **Add an explicit `Cancel crop` / `Back to picker` control inside `Crop one person` (`U7-DEF-04`).**
6. **Change Storage's `"None — space available"` pill to `"Within limits — space available"` and de-emphasize Setup's green `"Pause all"` button (`U7-DEF-10`).**
7. **Timestamp or collapse old Setup `Registration progress` rows and surface rejected-file reasons directly (`U7-DEF-06`, `U7-DEF-08`).**
8. **Handle PII/name searches (`John Smith`), `'wite'` spelling, and `"in another camera"` follow-ups with clear operator guidance (`U7-DEF-05`).**
9. **Explain why `Review search` is disabled when times lack a date (`U7-DEF-11`), and display `Location unassigned` guidance cleanly when no locations exist.**
10. **Fix `"connectedLast contact"` spacing (`U7-DEF-09`) and `"1 indexed segments ready"` singularization (`U7-DEF-11`).**

---

## 15. Missing or Incomplete Functionality (vs Planned Roadmap)

- **Expected Planned Features (Not Current Defects, Verified Absent or Gated):**
  - Natural-language object detectors (`backpack`, `bag`), vehicle search, activity detection (`walking`, `talking together`), unique people counting (`Count how many unique people`), person-by-name lookup, and local LLM fallback (future planned releases).
  - Real floor-plan / multi-floor direction overlays (planned).
  - Full automated guided installer onboarding without terminal setup code (`EDIT-062`).
  - Labelled accuracy threshold calibration (planned).
- **Blocked / Partial Coverage Checks in This Session:**
  - `Add folder` duplicate/invalid-date import submission (`2027-01-30`) avoided per non-destructive rule; `Camera map` publish/search-weighting toggle avoided per rule; destructive Storage retention/cleanup confirmation avoided per rule; multi-site switch not applicable (only 1 site present).
  - Coverage `More filters -> Filter by minute` automated check skipped before panel expand (`{}`).

---

## 16. Tests Requiring Manual Human Verification

1. **Actual Browser Zoom (`125%`, `150%`, `200%`):** Edge Playwright keystrokes did not trigger browser page zoom (`dpr` remained `1.0`); confirm readability and zero clipping at native Edge `125%`, `150%`, and `200%` across all 7 tabs.
2. **Physical / OS Print-to-PDF Dialog:** Print-emulated layout (`p8b_print_media.png`) and server **`Download PDF` (`journey-d7ee8631.pdf`, `63,091 B`)** both passed; complete one manual OS Print -> Save as PDF action via browser print dialog.
3. **Human U7 First-Time Uncoached Operator Trial ([operator_acceptance.md](operator_acceptance.md)):** Observe a real unfamiliar user performing sign-in, Setup connection (including `2027-01-30` vs `2026-12-30` correction & search during active indexing), search/lock/undo/save/reopen, and PDF export without hints.
4. **Full Multi-Camera External HDD & Cross-Machine Recovery Checks:** Verify on hardware / second Windows host per deployment checklist.

---

## 17. Recommended Implementation Priorities

1. **Immediate (Before Human U7 Trial):** Fix `U7-DEF-01` (draft survival on sidebar `Search`), `U7-DEF-02` (`P32`/`P37` prompt gating), `U7-DEF-03` (touch/keyboard confirmation on numbered detections), `U7-DEF-04` (`Cancel crop`), and `U7-DEF-07` (`Undo` after `Reject`).
2. **Short-Term U7 Polish:** Fix `U7-DEF-05` (`John Smith` / `'wite'` / `"another camera"`), `U7-DEF-06` & `U7-DEF-08` (Setup registration clarity), `U7-DEF-09`, `U7-DEF-10`, and `U7-DEF-11`.
3. **Gate Progression:** Complete manual actual-zoom + OS print check + uncoached Human U7 Trial + multi-camera/recovery checks before closing U7.

---

## 18. Final Readiness Recommendation

- **Status:** **HOLD — Do NOT mark U7 complete or proceed past M16 U7 yet.**
- **Rationale:** Core video playback, background indexing status, `D-01` photo search reliability (`6/6` zero hangs/503s), Coverage range enforcement, `Possible sightings` comparison, and PNG/PDF journey exports are technically solid. However, `U7-DEF-01` (sidebar `Search` losing an origin cropped photo) and `U7-DEF-02` (silently ignoring predictive/sequence prompt constraints) plus `U7-DEF-03`/`04`/`07` create real operator traps that should be resolved before an uncoached human U7 sign-off trial.

---

*Supporting scripts and screenshots saved exclusively under ignored directory `artifacts/qa/u7_browser/` (`phase1_results.json`, `phase2_3_4_results.json`, `phase4b_5_6_partial.json`, `phase6_7_8_results.json`, `phase7b_8_9_10_11_results.json`, `phase7c_8_results.json`, plus 25+ captured Edge PNGs and exported `journey-d7ee8631.png` / `journey-d7ee8631.pdf`).*
