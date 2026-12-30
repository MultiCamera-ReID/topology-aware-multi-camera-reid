# Independent Browser QA Report — Pre-R10e (R10a–R10d)

**Date:** 28 December 2026  
**Role:** Independent first-time operator walkthrough (no code fixes applied)  
**Scope:** PersonReId V2 Archive workspace (all 7 tabs), focusing on R10a–R10d against [operator_experience_revision_plan.md](../architecture/operator_experience_revision_plan.md) and [EDIT.md](../../../docs/guides/EDIT.md) (`EDIT-028` through `EDIT-040`).

---

## 1. Environment, Build & Test Data

| Item | Value |
|---|---|
| Repository | `topology-aware-multi-camera-reid` |
| Branch | `projectV2` |
| Commit at QA start (Sections 1–3a) | `c99a9cc` (*Implement R10d dedicated journey review and saved exports*) |
| Commit mid-session (Sections 4–7) | `4a18a85` (*Implement R10e searchable History and shared investigation labels*) — `personreid-local-web-1` and `personreid-local-backend-1` restarted mid-run (~8 min uptime when Sections 4–5 ran). Both states are called out explicitly below. |
| Primary preview | `http://127.0.0.1:5177/?site=1c239d67-8175-4d63-a8c0-9b4db5de2f4a` (`personreid-local-web-1` / API `8004` / Postgres `55441`) |
| Primary site | `SCOUT Sequence 1 - Eight Camera Playback` (`Asia/Kolkata`, 8/8 cameras fully indexed at `1,196 s` each when QA began; `search map off`; worker online `recent_workers: 1`; idle `current: 0`; `12.6 GiB` free above `1 GiB` reserve) |
| Disposable environment | `r8c-isolated` (`http://127.0.0.1:5192` / API `8052` / Postgres `55512`, `workers: 0`) — created fresh disposable site `R10d QA Disposable Map` with 2 cameras for map-mutation checks |
| Browser | Microsoft Edge via Playwright `1.66.1` (`artifacts/browser_test`), headless. *(Chrome DevTools MCP could not connect because `DevToolsActivePort` was not present; remote debugging was not enabled.)* |
| Viewports | Desktop `1440 × 900`, Phone `390 × 844` |
| Touch emulation | **Yes** — Playwright `has_touch=True, is_mobile=True` at `390 × 844` (emulated touch, not a physical handset) |
| Test media | Approved local SCOUT Sequence 1 playback frame fetched in memory (no query images, temporary tokens, or sensitive paths included in this report) |
| Safety check | Confirmed after QA that primary site `search map` remained `{"revision":null,"version":0,"available":true}`, `paused=False`, `current=0`, `8/8` cameras `1,196/1,196 s` searchable. Storage cleanup was previewed and cancelled. All mutating map checks used the disposable `r8c-isolated` site. |

---

## 2. Workflow Checklist

Legend: **Pass** (verified directly in browser), **Fail** (reproduced defect/mismatch), **Blocked** (could not execute due to a defect), **Unverified** (not reproducible safely or not exercised in this session), **Planned** (not yet scheduled for R10d).

### 2.1 Cameras (`/`)

| Check | Status | Notes |
|---|---|---|
| Synchronized playback & pause/resume | **Pass** | All 8 cameras rendered; paused wall held synchronized at `12:46:02 Asia/Kolkata` across Cameras 0–2. |
| Seek bar & restart | **Pass** | Seeking jumped wall clock & video elements cleanly; `Restart` returned clock to start. |
| Camera paging (8 / 4 / 1) | **Pass** | Selector switches between 8, 4, and 1 camera(s) per page cleanly. |
| Expand camera & return to grid | **Pass** | `Expand Camera 0` focused single view; `Back to grid` restored wall. |
| Open recording dialog (`Play footage`) | **Fail (minor)** | Dialog opened with matching camera/time (`Camera 0 · 12:59:59 · Asia/Kolkata`), but footer hint `Pause to select a person.` had low contrast on the dark bar and video showed loading spinner at capture time. See **D-06**. |
| Interval with no footage | **Unverified** | Primary site is 100% covered (`12:40:04–13:00:00`, all 8 cameras `1,196 s`); no gap interval available live. |
| `Find this person` from paused wall | **Pass** | Opened dedicated search-from-playback view with camera/time header and `Cancel and return to playback`; URL contained no frame/photo data. |
| `Find this person` from recording dialog | **Unverified** | Opened recording dialog (`Play footage`), but paused-frame capture inside the dialog was not completed after confirming the dialog's `Pause to select a person.` state. |
| Detection hover outline & enlarged crop | **Pass** | Hovering a detection left the person visible (transparent box outline) and showed matching `Enlarged preview` (`Person 1`). |
| Keyboard focus on numbered detections | **Pass** | Focusing numbered button `2` updated `Enlarged preview` to `Person 2` and enabled `Use this person`. |
| Touch tap on detection (`390 × 844`, emulated) | **Pass** | Tapping `1` inside the 5-column grid (`1`–`24`) showed `Enlarged preview / Person 1 / Use this person`. Minor button-wrapping polish noted (**U-05**). |
| Overlapping numbered choices & `Use this person` | **Pass** | `Use this person` stayed disabled until a person was previewed, then confirmed `Person selected`. |
| Detection retry (simulated HTTP `503`) | **Pass** (with UI defect) | Intercepted `503` surfaced alert and `Retry detection` button, but lacked spacing/button styling (**D-05**). |
| Cancel restores paused position & previous Search draft | **Pass** | Returning to playback kept Camera 0 paused at the same timestamp; prior Search draft survived intact. |
| Wall fullscreen, 9/16/25 layouts, speed selector, gap markers | **Planned** | R10f (`EDIT-034`). |

### 2.2 Coverage (`/coverage`)

| Check | Status | Notes |
|---|---|---|
| Date, time zone, recorded-hours vs full-day views | **Pass** | Toggle switched between `Recorded hours · 12:40:04 to 13:00:00` and `Full day · 00:00:00 to Midnight next day` in `Asia/Kolkata`. |
| Exclusive camera counts & separate playback count | **Pass** | Counted `8` cameras once (`Fully searchable: 8`, `0/0/0/0` for the other 4 buckets) with `Can watch / 8 of 8 cameras` reported separately. *(Earlier in the day before indexing completed, counts were `6` fully / `2` partly searchable.)* |
| Category filters, minute filter & `Clear filters` | **Pass** | Clicking cards/filters updated list; `Clear filters` restored all 8 cameras. |
| Partly searchable, watch-only, unavailable & missing intervals | **Unverified** | Primary site reached `8/8` fully searchable (`100%`) before this walkthrough; those non-ready states could not be exercised live without modifying site data. |
| Exact searchable interval handoff & draft isolation | **Pass** | Expanding Camera 2 and clicking `Search this interval` opened a separate Search draft prefilled with `Camera 2` and `2026-12-25 12:40:04 to 2026-12-25 13:00:00 Asia/Kolkata`, leaving the original draft untouched on return (`orig_draft_survived: true`). |
| Coverage camera row heading spacing | **Fail (visual)** | Every row renders `Fully searchableCamera 0` with no gap or separator (**D-03**). |

### 2.3 Search (`/investigate`)

| Check | Status | Notes |
|---|---|---|
| Text-only search (`25 Dec 2026, 12:45–12:47 IST`) | **Pass** | Returned `200 OK` and `20` candidate matches with `100% searchable`, `960 of 960 requested seconds across cameras`, and `Map off`. |
| Image-only search (`25 Dec 2026, 12:45–12:47 IST`) | **Fail (High)** | `POST /search-photo/detect` (`200`), `PUT /search-photo` (`200`), and `GET /indexing-schedules/search-times?image_only=true` (`200`) all succeeded, but clicking enabled `Review search` left `POST /search-plans` hanging with UI stuck on `Preparing review…` (`>60 s`, zero response logged by backend). Reproduced 3 times (**D-01**). |
| Image + text (combined) search | **Blocked** | Blocked by **D-01** (`POST /search-plans` hang when a photo is attached). |
| Automatic person detection & numbered selection | **Pass** | Uploaded SCOUT frame detected `10` people with crisp transparent outlines and numbered buttons `1`–`10` fitting cleanly above the fold. |
| Manual crop (`Crop`) | **Pass** | Cutout preview and four edge sliders (`Left`/`Top`/`Right`/`Bottom`) rendered cleanly. Confirm button sits below fold at `1440 × 900` (**U-03**). |
| Image removal (`Remove`) | **Pass** | Cleared `Person selected` and returned to empty photo state. |
| Invalid image (corrupt JPEG bytes & `.txt` MIME) | **Pass** | Corrupt JPEG showed `Cannot read this photo. Choose another file.` Non-image `.txt` rejected cleanly. |
| Missing date validation | **Pass** | Showed `A Few Details Needed` — `What date or time window should I search?` with `Set date and time` button. |
| Prompt date conflicting with selected date | **Pass** | Showed `Which time should I use, prompt or selection?` with `Set date and time`, `Use prompt`, `Use selection`, and `Update proposal`. |
| Overnight window & empty coverage (`24 Dec 23:50–25 Dec 00:05`) | **Pass** | Showed `Check Availability`, `0% searchable`, `0 of 7,200 requested seconds across cameras`, `Search skips gaps on 8 of 8 cameras. See excluded times`. |
| Excessive window (`>31 days`) | **Pass** | Blocked with inline alert referencing the 31-day cap. |
| Partial coverage scenario | **Unverified** | Site is 100% indexed (`25 Dec 12:40:04–13:00:00`); could not reproduce partial coverage live. |
| Recent searchable dates & `All searchable footage` | **Pass** | Both offered in the date picker (`2026-12-25 / 12:40:04 to 13:00:00`). |
| Scope change requires re-review before submission | **Pass** | Unchecking a camera disabled `Start search` until `Save reviewed scope` succeeded, updating the reviewed plan ID. |
| Submitted scope matches review & double-click sends 1 POST | **Pass** | Intercepting `/submit` confirmed a single `POST` targeting the revised `plan_id` after two rapid clicks (`intercepted_submit_count: 1`). |
| Grid / List toggle, `Play footage`, `Why this result?`, `Lock person` | **Pass** | Both views show crop, camera, timestamp, `Play footage`, `Lock person`, and expandable `Why this result?` with candidate-ranking disclaimer. |
| Localized timestamps in filter chips | **Fail (minor)** | Chips still show raw ISO-style strings (`2026-12-25 12:45 to 2026-12-25 12:47 Asia/Kolkata`) instead of localized format (**D-07**). |

### 2.4 Locked Person & Journey

| Check | Status | Notes |
|---|---|---|
| Lock match opens dedicated journey view (search form hidden) | **Pass** | `textarea:visible` count was `0`; dedicated `Person journey` workspace opened cleanly. |
| Open existing saved journey from History | **Pass** | Opened `Saved journey` directly with `0` `POST /submit` calls and **no** false `Finding matches` label. |
| Map / timeline / footage sync & repeated camera visit | **Pass** | Existing saved journey showed repeated `Camera 0` visits (`12:46:56 pm IST Accepted sighting` -> `12:46:59 pm IST Reference`) with schematic dashed arrow and matching labels. |
| Accept, Reject, Undo, Save & reopen (disposable journey) | **Pass** | Created a disposable journey from a fresh text search (`50005490-...`), accepted 1, rejected 1, verified `Undo decision` enabled, saved, returned to results (`20` cards), resumed locked journey, and reopened from History. |
| Single unified `Print or export journey` action | **Pass** | Exactly one export/print button (`Print or export journey`) shown. |
| Unsaved export guard (`Save and preview` vs `Preview last saved review`) | **Fail (medium)** | Clicking `Print or export journey` with unsaved edits shows an inline banner with **`Save and preview`** and **`Cancel export`** only — **`Preview last saved review` is missing** (**D-02**). |
| Export preview, PNG & PDF match saved order & exclude pending/rejected | **Pass** | Preview and downloaded PNG (`103,129` bytes) matched identically: `1. Camera 3 · Accepted sighting`, `2. Camera 4 · Reference`, `Excluded: 28 pending and 1 rejected sightings`, `Inferred route`, `Camera map off`, and `Indexed coverage` for all 8 cameras. Downloaded PDF (`64,861` bytes) had valid `%PDF-1.7` header/EOF. *(PDF text/page rendering was not visually inspected.)* |
| Missing footage handling (intercepted HTTP `404` on playback) | **Pass** | Saved journey remained completely readable (`Camera 4`, timeline, map). Player error state was scrolled below the fold at `1440 × 900`. |
| Duplicate `Saved journey` `<h2>` heading | **Fail (minor)** | Page emitted two `Saved journey` `<h2>` headings simultaneously when opened from History (**D-08**). |

### 2.5 History (`/history`)

| Check | Status | Notes |
|---|---|---|
| Mode, recording interval, outcome & actions accurate | **Pass** | Displayed mode, outcome, separate `Recorded footage` and `Search submitted` times, camera count, possible match count, `View results`, and `Open saved journey` where present. |
| Reopening results/saved journey avoids new search & false `Finding matches` | **Pass** | `submit_posts: []`; zero false `Finding matches` headings. |
| Literal `?` separator regression | **Pass** | None observed (`has_question_mark_sep: false`). |
| Searchable History, day groups, rename & pin | **Observed (R10e landed mid-run)** | Under `4a18a85`, `/history` already rendered `Saved journeys`, `Pinned searches`, `Name or description`, `More filters`, `Apply filters`, `Clear filters`, `Today` group, `Pin search`, and `Rename`. These were **not** exhaustively mutated/tested because R10e landed after the QA request was written and the primary site is not disposable. |

### 2.6 Camera Map (`/topology`)

| Check | Status | Notes |
|---|---|---|
| Diagram/list views, zoom, arrows, suggestions, version history | **Pass** | Diagram, List, zoom (`80%`), `Suggest once`, `Keep suggesting`, and `Version history` all rendered cleanly with zero errors. |
| Draft vs published vs `Use this map for search` separation | **Pass** | Primary site clearly showed `Search map off`, `No published map · 0 connections in draft`, `Draft saved`. |
| List view hides diagram-only tools | **Fail (minor)** | `Fit map to view` and `Focus neighbours` are **disabled** rather than hidden in `List view` (**D-04**). |
| Disposable site: place 2 cams, connect, save draft, publish, verify OFF -> enable ON | **Pass** | On `r8c-isolated` (`R10d QA Disposable Map`): publishing rev 1 kept search map OFF (`{"revision":null,"version":0}`); clicking `Use this map for search` set `{"revision":1,"version":1}`; Version history showed `Latest` and `Used For Search`. |
| Disposable site: restore earlier version & verify Search review uses active map | **Unverified** | Only 1 revision was published on the disposable site, and `r8c-isolated` has `workers: 0` / no indexed archive footage for running a Search review. |
| Guided empty-map setup & auto-layout preview/undo | **Planned** | R10g (`EDIT-035`). |

### 2.7 Setup (`/registry`) & Storage (`/storage`)

| Check | Status | Notes |
|---|---|---|
| Archive folder connection, scan/access status & `Add folder` dialog | **Pass** | Showed `/archive/scout_sequence_1_mp4` (`Connected`), `8 registered · 0 waiting · 0 need attention`, `Check worker access: The worker can read the registered file.`, and clear `Connect an archive folder` dialog (closed without changing settings). |
| Indexing status, last update & stage timings | **Pass** | Showed `100% searchable`, `Ready for search · 2.7 h out of 2.7 h`, `All eligible footage is ready`, `Detecting and tracking people: 51m 51s · 12 segments · 52s per video minute`, `Preparing photo search: 52m 10s · 12 segments · 52s per video minute`, `Preparing text search: 1h 12m 23s · 12 segments · 1m 13s per video minute`, `Last segment processed 28/12/2026, 5:07:18 pm`, `Last checked 28/12/2026, 6:56:28 pm`. |
| Live stage transition in open panel | **Unverified** | Primary site reached `100%` (`current: 0`, idle) before this walkthrough; earlier in the day `Camera 3` tracking had visibly progressed, but no live transition remained to observe under `c99a9cc`/`4a18a85`. |
| Site storage limit, server disk, DB total & retention | **Pass** | Clearly separated `96.09 MiB of 10 GiB used` (`57.42 MiB` features + `38.66 MiB` previews), `12.6 GiB above reserve` (`13.6 GiB free`, `1 GiB` reserve), `143.69 MiB in PostgreSQL across all sites`, and original archive disclaimer. |
| Cleanup preview & cancel | **Pass** | `Preview cleanup` explained lost coverage, saved review impact, validity timestamp (`Valid until 28/12/2026, 7:01:41 pm`), and `0 indexed segments eligible for vector removal`. Cancelled cleanly with no changes. |
| Actual destructive cleanup & camera assignment mutations | **Unverified** | Intentionally skipped on the primary site to preserve existing data; disposable `r8c-isolated` has no indexed footage/worker for end-to-end cleanup. |

### 2.8 Cross-App Navigation, Keyboard & Mobile (`390 × 844`)

| Check | Status | Notes |
|---|---|---|
| Tab switching & browser `Back` | **Pass** | `Coverage` -> `Storage` -> `Back` restored `/coverage?site=<site>`. |
| Visible keyboard focus | **Pass** | Verified `3px solid rgb(25, 182, 170)` focus ring on nav links. |
| Dialog dismissal (`Escape`) | **Pass** | Closed preview/admin dialogs cleanly. |
| Horizontal page overflow at `390 × 844` | **Pass** | Zero page-level overflow on all 7 tabs. |
| All 7 tabs discoverable at `390 × 844` without hidden swipe | **Fail (planned R10i)** | Nav bar exposes `370 px` for `713 px` of links: only `Cameras`, `Coverage`, and `Search` fit fully; `History` is clipped (`Hist`) and `Camera map`, `Setup`, and `Storage` require an undiscoverable horizontal scroll (**P-01** / `EDIT-037`). |
| `<main>` landmark across tabs | **Fail (minor a11y)** | `/history`, `/topology`, and `/storage` have **no `<main>` landmark** (`has_main_landmark: false`) (**D-09**). |

---

## 3. Defects Found

### Functional & Specification Defects

- **D-01 — High · Image-only `Review search` hangs indefinitely (`POST /search-plans`)**
  - **Route:** `/investigate?site=<site>`
  - **Steps:** Upload a valid frame -> wait for detection -> select numbered person -> click `Use this person` -> click `Set date and time` -> enter `2026-12-25T12:45` to `2026-12-25T12:47` -> click enabled `Review search`.
  - **Expected:** `POST /v2/sites/<site>/search-plans` responds with a reviewed scope preview (or clear error) within a few seconds.
  - **Actual:** `search-photo/detect` (`200`), `PUT /search-photo` (`200`), and `GET /indexing-schedules/search-times?image_only=true` (`200`) succeed, then `POST /search-plans` stays in flight with UI stuck on `Preparing review…` (`>60 s` timeout, zero response logged by `uvicorn`). Meanwhile text-only `POST /search-plans` returns `200 OK` immediately.
  - **Impact:** Blocks both image-only and combined searches from reaching review/submission.
  - **Evidence:** Reproducible across 3 runs (`qa_02c`, `qa_05`, `qa_05b`); captured screenshot `03_image_review_diag.png` and `uvicorn` access log showing no completion line for the photo `POST /search-plans`.

- **D-02 — Medium · Unsaved export prompt omits `Preview last saved review`**
  - **Route:** `/investigate?site=<site>&request=<id>` (locked journey with unsaved decisions)
  - **Steps:** Accept 1 sighting and reject 1 sighting without saving -> click `Print or export journey`.
  - **Expected (R10d / QA checklist):** Offer both `Save and preview` and `Preview last saved review` (when a saved version exists) so an operator can export the last saved review without committing trial edits.
  - **Actual:** Inline amber banner shows `"Save the review before exporting."` with only **`Save and preview`** and **`Cancel export`**.
  - **Evidence:** Screenshot `04_unsaved_export_prompt.png` (`unsaved_export_dialog_open: false`).

- **D-03 — Low/Visual · Missing space/separator between Coverage status and camera name**
  - **Route:** `/coverage?site=<site>`
  - **Steps:** Scroll to the camera list.
  - **Expected:** Clear visual separation between category badge and camera name (e.g. `Fully searchable · Camera 0`).
  - **Actual:** Renders concatenated text **`Fully searchableCamera 0`**, **`Fully searchableCamera 1`**, etc.
  - **Evidence:** Screenshot `02_coverage_cam2_expanded.png`.

- **D-04 — Low · Camera map `List view` disables rather than hides diagram-only tools**
  - **Route:** `/topology?site=<site>`
  - **Steps:** Click `List view`.
  - **Expected (`EDIT-035`):** Hide diagram-only tools (`Fit map to view`, `Focus neighbours`) in list view.
  - **Actual:** Both buttons stay visible in the toolbar, merely disabled.
  - **Evidence:** Screenshot `06_map_main_list.png` (`list_view_hides_fit: false`).

- **D-05 — Low/Visual · Retry detection alert lacks spacing & button styling**
  - **Route:** `/investigate?site=<site>` (via `Find this person` when detector returns HTTP `503`)
  - **Steps:** Pause Camera 0 -> trigger `Find this person` with detector returning `503`.
  - **Expected:** Readable alert message separated from a styled `Retry detection` button.
  - **Actual:** Renders jammed text **`QA simulated detector unavailableRetry detection`** with no gap or button border.
  - **Evidence:** Screenshot `01_ftp_retry_alert.png`.

- **D-06 — Low/A11y · Low contrast in recording dialog footer**
  - **Route:** `/` -> `Play footage` modal dialog
  - **Steps:** Open `Play footage` for Camera 0.
  - **Expected:** Legible hint text matching WCAG contrast against the dark footer bar.
  - **Actual:** `Pause to select a person.` renders in dark teal on dark slate background.
  - **Evidence:** Screenshot `01_recording_dialog.png`.

- **D-07 — Low · Raw ISO-style timestamps remain in filter chips & playback source banner**
  - **Route:** `/investigate?site=<site>`
  - **Steps:** Set a date window or open `Find this person` from paused footage.
  - **Expected (`EDIT-040`):** Human-readable site-local date format with time zone (e.g., `25 Dec 2026, 12:45:00 PM IST`).
  - **Actual:** Filter chips render `2026-12-25 12:45 to 2026-12-25 12:47 Asia/Kolkata` and playback header renders `Camera 0 / 2026-12-25 12:59:59.900 (Asia/Kolkata)`.
  - **Evidence:** Screenshots `03_review_summary.png`, `03_val_overnight_empty.png`, `01_ftp_wall_detected.png`.

- **D-08 — Low/A11y · Duplicate `Saved journey` `<h2>` heading**
  - **Route:** `/investigate?site=<site>&request=<id>&journey=<id>`
  - **Actual:** DOM contains two simultaneous `Saved journey` `<h2>` headings (`["Site administration", "Today", "Saved journey", "Saved journey"]`), noisy for screen-reader heading navigation.

- **D-09 — Low/A11y · Missing `<main>` landmark on `/history`, `/topology`, and `/storage`**
  - **Actual:** `document.querySelectorAll("main").length === 0` on all three routes.

---

## 4. Usability & Polish Issues (Non-blocking)

- **U-01 (Coverage):** `"Times shown in Asia/Kolkata"` sits slightly above the baseline next to `Latest date`; `"Show incomplete cameras and gaps"` looks like plain centered text rather than a button/filter chip; overview mixes `/` separators (`Can watch / 8 of 8 cameras / ...`) with `·` separators used elsewhere.
- **U-02 (Find this person, `1440 × 900`):** On full-HD (`1920 × 1080`) paused wall frames, the numbered buttons (`People in this frame: 1 2 3 4 5`) sit below the fold and `Use this person` is partially clipped at initial open (`01_ftp_wall_detected.png`). Setting a `max-height` on the frame preview (as already naturally occurred for the smaller poster frame in `03_image_detected.png`) keeps everything visible without scrolling.
- **U-03 (Manual crop, `1440 × 900`):** Confirm button below the 4 edge sliders sits below the fold (`03_image_manual_crop.png`).
- **U-04 (Setup):** `Rescan folder`, `Check registered files`, and `Check worker access` render as giant full-width primary green bars, competing visually with the main indexing progress card (`07_setup_expanded.png`).
- **U-05 (Touch `390 × 844`):** In `Enlarged preview`, `Use this person` wraps tightly across two lines next to the crop thumbnail (`01_ftp_touch_390.png`).
- **U-06 (Storage):** Displays `"202.6 estimated days before the budget fills."` — decimal precision on a short 2.7-hour archive may imply more accuracy than the sample supports (`EDIT-039`).
- **U-07 (History / `4a18a85`):** The `Saved journeys` / `Pinned searches` bar and `Search History` card are clean and clear; because `4a18a85` landed mid-run, R10e deserves its own focused QA pass covering rename persistence, pin persistence, concurrent edits, and filter pagination.

---

## 5. Planned Work & Environment Limitations

### Planned (Not Defects Against R10d)
- **P-01 (`EDIT-037` / R10i):** Mobile `390 × 844` navigation clips 4 of 7 tabs behind a `370 px` / `713 px` horizontal scroll strip instead of a labelled menu/drawer.
- **P-02 (`EDIT-034` / R10f):** 9/16/25 camera wall layouts, wall fullscreen, speed control, and timeline gap markers.
- **P-03 (`EDIT-035` / R10g):** Guided empty-map walkthrough, auto-layout preview with undo, and grouped `Build map` / `Suggestions` / `Versions` controls.
- **P-04 (`EDIT-039` / R10j):** Consistent terminology polish across Storage (`Search storage limit`, `Server storage`, rounded forecasts).

### Environment Limitations & Items Not Verified
1. **Chrome DevTools MCP unavailable:** `DevToolsActivePort` not present; tests executed via headless Microsoft Edge (`Playwright 1.66.1` in `artifacts/browser_test`).
2. **Emulated touch only:** Touch tap checks used Playwright `has_touch=True` at `390 × 844`, not physical touch hardware.
3. **Mid-session repo advance:** Branch moved from `c99a9cc` (R10d) to `4a18a85` (R10e) between Sections 3 and 4; History was viewed on `4a18a85`.
4. **Full coverage on primary site:** All 8 cameras finished indexing (`1,196/1,196 s`), preventing live checks of partly searchable, watch-only, unavailable, no-footage wall intervals, partial-coverage Search, and live Setup stage transitions.
5. **Disposable worker absent:** `r8c-isolated` (`5192`/`8052`) has `workers: 0` and no indexed archive footage, so restoring an older map revision into Search review, destructive cleanup execution, and camera-assignment mutations were left **Unverified**.
6. **PDF visual inspection:** Downloaded PDF passed binary header/EOF validation (`%PDF-1.7`, `64,861` bytes), but rendered PDF pages were not visually opened.
7. **Recording-dialog `Find this person` completion:** Opened the recording dialog and observed the `Pause to select a person.` footer hint; did not complete full detection/cancel round-trip inside the modal.
8. **Image-only & combined Search result rendering:** Blocked by **D-01**.
9. **Identity accuracy:** Out of scope — functional QA only (no ground-truth labels evaluated).

---

## 6. Recommendation: Fix Before R10e vs. Can Wait

### Fix Immediately (Before Proceeding / Merging R10e)
1. **D-01 (High):** Diagnose and fix the hanging `POST /v2/sites/<site>/search-plans` request when a photo is attached (blocks both image-only and combined Search). Re-run full text / image / combined verification afterward.
2. **D-02 (Medium):** Either add `Preview last saved review` to the unsaved export banner or formally revise R10d/EDIT-032 acceptance if save-before-export is the intended final contract.
3. **D-03 & D-05 (Quick CSS wins):** Add separator/spacing in Coverage camera rows (`Fully searchableCamera 0`) and spacing/button styling on the `Retry detection` alert banner.

### Can Wait for Scheduled R10 Stages
- **D-04** (`List view` hiding diagram-only map tools) -> **R10g** (`EDIT-035`).
- **D-06, D-07, D-08, D-09** (dialog footer contrast, raw ISO chip/header timestamps, duplicate `Saved journey` `<h2>`, missing `<main>` landmarks) -> **R10j** (`EDIT-040`).
- **P-01** (`390 px` nav menu) -> **R10i** (`EDIT-037`).
- **U-01–U-06** (frame `max-height`, full-width Setup buttons, forecast rounding, coverage header alignment) -> **R10h / R10j**.
- **Dedicated R10e QA pass:** Because `4a18a85` landed mid-session, run a separate check on History filtering, pagination, rename, pin, and saved-journey shortcut on disposable data.
