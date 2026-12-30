# SCOUT | Current product review

**26 December 2026 · projectV2 · commit `91d82ff` · through M15**

Use this guide alongside the [local application](http://localhost:5176/). The first half follows an operator through the product. The second half follows the same footage through the software and explains what survives after the investigation. The last section is a worksheet for deciding what to change.

This is a snapshot of the implementation before the proposed revision. I read the React screens, styles, API handlers, worker, storage and model code, migrations and milestone records. I also read the running preview's site, archive, topology, investigation and cache responses and API schema. The screen descriptions come from the implementation. I did not interactively exercise every control, run new searches or repeat earlier benchmarks. Numbers labelled M11, M14 or M15 are earlier project evidence. Local links require the preview services and the same database.

## Reading map

- [Try the current demo](#try-the-current-demo)
- [Understand the two applications](#understand-the-two-applications)
- [Browse cameras, coverage and video](#browse-cameras-coverage-and-video)
- [Plan and run a search](#plan-and-run-a-search)
- [Review results and history](#review-results-and-history)
- [Understand the camera map](#understand-the-camera-map)
- [Connect a building](#connect-a-building)
- [Control background processing and storage](#control-background-processing-and-storage)
- [Follow a request through the backend](#follow-a-request-through-the-backend)
- [Explore the older recording workflow](#explore-the-older-recording-workflow)
- [Assess readiness for 32 cameras](#assess-readiness-for-32-cameras)
- [Find the implementation](#find-the-implementation)
- [Record revision decisions](#record-revision-decisions)

## Try the current demo

SCOUT helps an operator look for a person in **recorded video**. It can show footage before running AI, plan a search from an English description, process relevant time segments, reuse previous analysis, rank candidate images and suggest which observations might belong together across cameras. The operator checks those suggestions against video.

1. Open [Cameras on the populated site](http://localhost:5176/?site=994573ce-32b6-479c-94e8-ec101ae586f2&day=2026-12-25). Choose **SCOUT Sequence 1 Frame Demo** if needed. The preview also lists **M5 Demo Campus**. Each site has its own catalogue.
2. Choose **Latest** or 25 December 2026. Leave the minute empty. Open **Play footage**. These are short videos made from SCOUT image sequences with an assigned calendar date. They do not represent the current day at a live building.
3. In **Coverage**, expand a camera. The demo has only one minute per camera. A tiny coloured line against a full day is expected.
4. In **History**, choose **Review** on a red jacket request. This is the quickest way to see an existing investigation. To see how planning works, use **Search** and paste the exact prompt below.
5. Read the missing seconds, camera selection and job estimate. **Plan this search** prepares a proposal. **Start archive search** submits it and adds an investigation. Reviewing existing results can also need the local AI worker.
6. Compare two candidate crops with their surrounding footage. Expand **Compare topology and appearance** and look for a changed link. A search can legitimately produce no changed links or no multi-camera journey.
7. Visit **Camera map**, **Setup** and **Storage**. You can inspect the configuration without publishing a graph, registering files or running cleanup.

> Find a person in a red jacket on 2026-12-25 between 12:40 PM and 12:41 PM

### What the running preview contained

| Item | Observed value | How to interpret it |
|---|---|---|
| Site clock | Asia/Kolkata | The API's 07:10:04 UTC corresponds to 12:40:04 local time. |
| Footage | Cameras 0–7, eight files, each 12:40:04–12:41:04 | Eight camera-minutes in total. The underlying dataset can be much larger than the registered demo. |
| Named locations | None on this site | The east entrance example in the prompt box needs a configured location. Use the red jacket prompt above for this demo. |
| Camera relationships | Revision 1, 46 directed transitions and 5 overlapping pairs | The site can compare travel evidence even without named places. |
| Analysis | 24 completed feature jobs, zero pending in the cache response | Eight segments × three stages. This tells you about processing, not how many people were found. |
| Managed cache | 3,241,188 vector bytes and 2,519,291 bytes across 939 managed files | 5,760,479 bytes total against a 10 GiB budget. Zero pending or failed removals. The forecast was unavailable. |

**Why a completed search can say partial.** The prompt starts at 12:40:00. Each recording starts four seconds later. The last four seconds of each file fall outside the requested minute. That leaves 56 seconds × 8 = 448 of 480 requested camera-seconds. The worker can finish every job and still be missing 32 camera-seconds. A different prompt ending at 12:42 covers all eight files but introduces an even larger gap.

## Understand the two applications

The browser exposes two generations of the product. They share a backend and some models. Their entry points and units of work differ.

| Question | Current archive workspace | Legacy recordings |
|---|---|---|
| Where do I start? | [Cameras](http://localhost:5176/) | [Legacy recordings](http://localhost:5176/legacy) |
| What do I select? | Site, cameras, calendar time | A recording session or saved processing run |
| How does video arrive? | Register files visible to the server | Upload videos to a session or open an existing run |
| Where do I search? | [Search](http://localhost:5176/investigate) | [Person Search](http://localhost:5176/search) |
| What can I provide? | English prompt, scope edits and follow-ups | Person number, gallery filters, reference image or description where supported |
| What is a match? | A ranked observation with suggested groups for this request | A candidate or predicted identity within a run |
| Where is the map? | Site connections at `/topology` | Run graph, layout and revisions at `/map` |
| What can I keep? | Submitted request history, subject to cache and source availability | Run results and legacy journey export tools |

**“No completed recordings”** comes from the older Person Search screen. Registering V2 files does not create a completed V1 run. Use **Search** in the archive sidebar for those files. Conversely an uploaded session does not automatically populate the site's archive. A link containing `/?run=…` deliberately opens the old camera board.

### Navigation and layout

On desktop the dark teal sidebar carries the SCOUT logo, seven destinations and a separate Legacy recordings link at the bottom. The active page is highlighted. A white top bar contains the site selector, site time zone and refresh icon. The main area uses a pale background, panels, green actions and expandable details. At widths up to 960 pixels navigation moves above the content, scrolls sideways and the setup grid becomes a single column.

The site in the URL wins, then the browser's remembered site, then the first returned site. Switching site navigates to the same section with a new site ID. Refresh reloads the page. Treat unfinished form edits, expanded cards and unsaved search scope as temporary. With no sites, the workspace offers **Connect your first archive** and links to Setup. Shared loading panels show a loading message and offer **Try again** on failure.

## Browse cameras, coverage and video

### Cameras

The opening screen is a wall of recorded stills. **Search archive** opens the selected site's search page. The link carries the site only. Selecting a minute or filtering a camera here does not prefill the search plan.

| Control or label | What it does | Detail that can be easy to miss |
|---|---|---|
| Archive day | Loads recordings overlapping a calendar day in site time | Initially uses the latest available recording start date, falling back to today. |
| Filter by minute | Keeps files overlapping that minute | It filters files. The poster and first Play action still use the file's beginning. |
| Latest | Returns to the default date and clears the minute | A typed camera name filter stays in place. |
| Cameras with footage | Counts distinct cameras with at least one issue-free file in the time selection | The count is site-wide even when a name filter hides cards. |
| Filter cameras | Matches part of the camera name, ignoring case | This does not search location names or examine frames. |
| Source status and Manage | Shows configured channel count or a root/mapping warning for local sources and links to Setup | Folder reachability alone cannot establish recording continuity. |
| Camera tile | Shows name, assigned location or unassigned label, first usable recording's poster and start time | A missing poster may mean decoding failed even when a catalogue row exists. |
| View intervals | Expands the individual files, times, issues, playback and processing details | Use this to choose a later file instead of the first playable one. |

The UI distinguishes no catalogue entries for the selection, no cameras configured, no names matching the filter, an individual camera with no recording and a source issue. If the entire page looks empty, check the site and **Latest** before reconfiguring anything.

### Coverage

[Coverage](http://localhost:5176/coverage) uses the same day, minute, name and source controls. Each camera has a recording count and a day strip labelled 00, 06, 12, 18 and 24. Teal shows catalogue intervals that pass the source checks, orange shows issues and grey is the uncovered background. With a minute filter, other files are hidden. Expand the row for precise times. A gap can mean a missed import, recorder deletion or a real outage. The strip cannot diagnose which happened.

The expanded segment status combines the tracking, appearance and semantic stages. The code gives failures priority, then active work, queued work and expiry.

| Label | Meaning |
|---|---|
| Unprocessed | No matching stage status is available. Video may already play. |
| Queued / Processing | A stage is pending or leased to a worker. |
| Partial | Some stage information exists without three complete stages or a higher-priority state. |
| Indexed | All three expected stages for the current configuration completed. A segment can contain zero detections. |
| Failed | At least one stage failed or was blocked by a prerequisite. |
| Expired | Cached work was evicted. A new search may rebuild it. |

### Playback dialog

**Play footage** is shared by camera cards, intervals and results. It opens a dialog with camera, time, zone, close button and a muted player with standard controls. A result opens up to five seconds before the observation. The default clip lasts up to 15 seconds and stops at the file boundary. Earlier and Later step by 15 seconds. Return to event restores the lead-in. The recording slider chooses a position and **Jump** loads that point. The player's own seek bar covers just the loaded clip.

The server accepts a recording revision and offset, resolves the mapped source, checks current availability, channel, stored fingerprint metadata, size and modification time, and bounds the response to 30 seconds. It can return a JPEG poster or use PyAV to produce silent H.264 video in memory. A changed file needs review. There is no automatic handoff to the next recording, live feed, synchronized V2 video wall or person overlay in this player.

## Plan and run a search

### What the English box understands

[Search](http://localhost:5176/investigate) opens **Search camera archive**. The form accepts up to 2,000 characters. Expand **Available search capabilities** to see the evidence each supported type uses and reasons for unavailable capabilities. The first step is a rule-based English parser. It recognizes particular words and patterns. It can miss unfamiliar phrasing, so read the proposal even if the sentence sounded unambiguous.

| Example input | What SCOUT tries to do |
|---|---|
| Find a person in a red jacket on 2026-12-25 between 12:40 PM and 12:41 PM | Plan a person search across the site. Without a place constraint, check which cameras are included. |
| Find a person in a blue shirt yesterday and show the earliest 5 | Requests up to five representative sightings ordered by time. |
| Find a person near East Gate yesterday from 9 AM to 10 AM | Look up the configured location and expand to neighbouring cameras. Requires a matching location on that site. |
| Which cameras were offline yesterday? | Report catalogue coverage by camera. This query does not run AI or contact hardware. |
| Which camera had the most person tracklets yesterday? | Read completed tracking data, list leaders including ties, counts, processed segments and coverage. |
| How many people entered yesterday? | Explain why unique people or entries cannot be counted reliably. |
| Find someone carrying a backpack yesterday | Flag unsupported object search. |
| Find someone running yesterday | Flag unsupported activity recognition. |
| Find an abandoned package yesterday | Report unavailable object or event analysis. |
| Find something suspicious this morning | Ask for observable criteria and an exact time window. |

A **tracklet** is a sequence of detections linked within one camera segment. One person may produce several tracklets when lost and reacquired, crossing segment boundaries or changing cameras. The statistics panel counts those fragments. It can show **insufficient index** if there is no completed tracking. A partial index can also undercount what is visible. The remedy for an unprocessed interval is a person search or schedule covering it.

**Current appearance vocabulary**

- Colours include black, blue, brown, gray, grey, green, orange, pink, purple, red, white and yellow.
- Clothing includes coat, dress, hoodie, jacket, jeans, pants, shirt, shorts, skirt, sweater, top, trousers and uniform.
- The backend builds a short description from recognized colours and clothing, falling back to “a person”. Calendar, place, ordering and quantity are handled separately. A detailed sentence can lose information, including which colour belongs to which garment. Removing a word does not create a reliable negative visual filter.
- Results default to 20 in relevance order. Recognized quantity phrases include first, earliest, latest, last, top and show with a number. The cap is 100. “Earliest” orders the selected representative sightings. It cannot establish when someone first entered the building.

**Time rules**

The parser uses the site's time zone for today, yesterday and explicit dates such as `2026-12-25`. It recognizes numeric last/past minutes, hours, days or weeks. “Last week” means the previous seven days. Use “between … and …” or “from … to …” with a date. A date alone selects its day up to the present. A range ending at or before its start can extend into the following day. A future start, missing date for a clock range or vague period can trigger clarification. The browser's time zone is used for manual scope and schedule edits. If reviewing another region, compare the displayed zones before saving.

### What happens after Plan this search

1. **Proposed search** shows status, interpreted intent, warnings, limitations and clarification prompts. A coverage or tracklet request can answer immediately from existing records.
2. For a person request, read **Person attributes**, **Recognized places**, **Topology** and **Time**. Check the selected camera count and the individual camera choices. A location expansion can add cameras that you did not explicitly name.
3. In **Review camera and time scope**, adjust cameras and start/end. Choose **Save reviewed scope**. This creates a replacement proposal and recalculates coverage and cost. Submission is disabled while changes are unsaved or there are no segments.
4. Check covered and missing seconds per camera. Review new, shared and cached jobs and expected processing time. A cached request can still require text encoding and retrieval. Overlapping current files for the same camera may need correction before submission.
5. Use **Refine this plan** to change one part. Examples include “also include East Wing”, “exclude East Gate”, “change to a blue shirt instead”, “show the earliest 5” and “show five more”. Place names must exist. An explicit time replaces the earlier time. Otherwise the existing time and scope can carry forward. Ambiguous instructions such as “move it earlier” can require another turn.
6. The conversation panel retains the turns on the plan. A successful follow-up creates a new reviewable plan. A clarification can stay on the current context. Plan review does not start the detector. Work plans expire after ten minutes, so refresh the proposal if necessary.
7. Choose **Start archive search**. The UI polls for progress. **Pause**, **Resume** and **Cancel search** depend on request state. Pausing affects this request's interest in the jobs. A job shared with another request may continue. **Use this prompt again** copies text back into the input. Review any manual scope changes again.

## Review results and history

### Reading the evidence

During processing, partial candidates may appear and change. The page identifies missing seconds and failed or blocked work. **Completed** means the requested work finished without the reported gaps or failures. **Partial results** means some coverage or processing is missing. An empty result list is inconclusive if footage, tracking or usable crops were absent.

| What appears | What it actually measures |
|---|---|
| Cropped person image | A selected observation from a local track. Check the full scene to distinguish nearby people. |
| Camera and time | Where and when that observation was recorded according to the registered clock. |
| Cosine similarity | How closely the image vector matches the text description. A high number can still show the wrong individual. |
| Detection confidence | The detector's support for a person box. It says nothing about the person's identity. |
| Appearance group | A proposed grouping based on visual similarity between tracks. |
| Topology group | A second grouping that also considers configured camera connections and compatible timing. |
| Play footage | Opens the source clip at the observation with surrounding context. |

**Possible journey** appears when a topology group includes more than one camera name. Expand it for time-ordered links to the matching cards. It is a sequence of observed moments with unobserved gaps. The suffixes of group IDs are convenient labels inside the request. A later query can produce different groups.

**Compare topology and appearance** shows the pinned topology revision, link counts for the two approaches and changed pair count. Up to eight pair examples show camera names, appearance similarity, topology score, reason and whether timing was used. The pair's raw appearance cosine is transformed to `(cosine + 1) / 2` before adjustment. Subtracting the two displayed numbers directly can misstate the effect. The API also provides a normalized baseline and score delta.

V2 currently gives the operator playback and comparison. There is no integrated archive action here to confirm or reject a match, lock an identity, submit a reference photo, save an immutable case or export a journey report. Several similar-looking tools exist in the older workflow below.

### History

[History](http://localhost:5176/history) lists submitted prompt investigations, newest first, 25 per page. Each panel shows prompt, requested interval, submission time, state and jobs complete. Previous and Next move through pages. **Review** opens the request in Search. A proposal that was never submitted is outside this list.

The UI derives labels from several fields. For example, the preview returned a request with raw state `queued` and 24/24 jobs done. The screen shows **Processing finished** in that case. It can instead show paused, cancelled, expired, issues or in progress. Open Review for the coverage verdict. History reconstructs results using available features and the worker. It does not preserve a frozen copy of every result or video. Expired analysis may need a new search, and playback still requires accessible source files.

## Understand the camera map

[Camera map](http://localhost:5176/topology) shows the published graph revision, connection count and a card for each camera. A card lists incoming and outgoing edges, so the same connection can appear on both endpoint cards. A single arrow means directional travel with fastest, typical and slowest seconds. A double arrow means overlapping views. Isolated cameras show **No known connections**. **Edit connections** jumps to the topology section of Setup. The current V2 map is a relationship list. Floor plans and camera positions belong to a different run-based editor.

### Where topology changes the answer

Imagine a campus with 32 cameras. East Gate contains camera A. Camera B sees the corridor and C covers a second angle of the gate. A→B typically takes 30 seconds and A↔C overlaps. The other 29 cameras have no direct link to A in this example.

- **Before processing**, “in East Gate” selects cameras in the named location and its children. “Near East Gate” also adds direct neighbours for the relevant period. This proximity expansion considers either endpoint of a connection. It can propose A, B and C instead of all 32. The operator can correct it. The saved time depends on coverage and existing cache.
- **After retrieval**, imagine two similar jackets. The corridor sighting 30 seconds later and the simultaneous second gate view have different supporting evidence. The association code can use travel time for the former and overlap for the latter. A route configured in one direction does not automatically establish the reverse journey.
- **Where it stops**, the comparison runs on the returned candidate tracks after text ranking and the result limit. It cannot restore a correct observation excluded from the camera set or below that limit. The main text list keeps its order. The topology comparison can change which cards form a suggested journey.

Unknown routes contribute neutral evidence. Timing is used only when clock revision identifiers match and timing data is usable. Equal labels alone cannot prove physical synchronization. Uncertain connections receive less weight. A query with no place constraint can still use a published graph during association. The “No location constraint” label refers to planning.

### Editing the graph

In **Setup → Camera topology**, choose directed transition or overlapping views and the two cameras. For travel, enter fastest, typical and slowest seconds. The initial form values of 10, 30 and 60 are placeholders for local judgement. Add optional distance, uncertainty, evidence/provenance and effective dates with offsets. Mark unmeasured links accordingly. Use separate directed entries where both directions are supported.

**Add relationship** and **Remove** edit the local draft. **Publish topology revision** saves a new immutable version. The server checks camera membership, self-links, travel bounds, conflicting entries and stale revisions. Warnings can identify isolated cameras or high uncertainty. Plans retain a revision so subsequent edits can be distinguished from the old graph. The API exposes history. The current operator screen focuses on the latest revision.

## Connect a building

[Setup](http://localhost:5176/registry) is the camera registry. Think of it as the address book and clock information SCOUT needs before it can turn “East Gate yesterday” into specific seconds of specific files. The current forms combine installation, maintenance, graph editing and schedule administration on one page.

### What the building must provide

The working integration is a **local folder or mounted share** containing readable video files. The installation must make the same files visible to both the API and the native processing worker. The operator's browser can run on another machine if the installation makes the application reachable. In this preview the ports are bound to the local machine.

A vendor web viewer account alone gives SCOUT no file path, time mapping or playback API. If that is the only access, an authorized export into a readable folder can support a limited pilot. Automated access needs an appropriate vendor integration or accessible archive share. There is no universal NVR login, ONVIF discovery, proprietary playback adapter or continuous live RTSP ingest in this workflow. The manual source option can record a reference. It cannot turn such a login into playable media.

### Installation example

Suppose the server can read a folder with this structure. These are illustrative names.

```text
archive/
  Recorder-A/
    channel01/20261225_090000.mp4
    channel02/20261225_090000.mp4
```

| Setup concept | Example | Reason it exists |
|---|---|---|
| Site | North Campus, Asia/Kolkata | Separates installations and interprets local calendar times. |
| Location | Main Block → East Gate | Gives prompts a place name and hierarchy. |
| Camera | Gate facing road | Keeps a stable label even if the recorder channel changes. |
| Source | Local folder at `/archive/Recorder-A` | Tells the server where files can be found. |
| Channel folder mapping | `1=channel01` and `2=channel02`, one per line | Resolves recorder channel numbers to subfolders. |
| Channel assignment | Source A channel 1 → Gate facing road, effective before 09:00 | Explains which physical view the channel represented at that time. |
| Filename time format | `%Y%m%d_%H%M%S` | Reads 25 December 2026 at 09:00:00 from the filename. |
| Clock revision | `filename-time-v1` | Identifies the time interpretation used for this registration. |
| Recording revision | File fingerprint, interval, assignment and clock | Preserves what a previous search was based on when a file or clock changes. |

### What to do in Setup

1. **Create or edit a site.** Choose Create a site in the page selector, name it and review the time zone, initially taken from the browser. Existing sites have Refresh and Edit site. Changing a label does not teach the software a camera's physical position.
2. **Add locations.** Choose Site level or a parent. Rename or move an existing location through the expandable editor. A camera can remain unassigned. It can appear in a site-wide search while a named area search misses it.
3. **Add camera.** Register its name and location. Select an existing row to edit it and expose channel assignments and recorder sources. The source controls can be easy to miss before a camera is selected.
4. **Create a source.** Choose local folder or manual. For a folder enter the server mount, channel mappings, filename format and clock revision. Select a source to edit settings. A credential reference field can be retained by leaving it blank. This field alone supplies no vendor connector.
5. **Assign channel.** Select source, enter channel and a start timestamp with offset, such as `2026-12-25T08:00:00+05:30`. Leave the end open for an ongoing assignment. End a previous assignment when the channel is reused. The recording must fit inside the assignment. The database guards against overlapping assignment periods for the same source channel.
6. **Scan archive folder.** The server recursively enumerates mapped folders, skips symlinks and considers AVI, M4V, MKV, MOV, MP4 and TS extensions. The browser requests 1,000 candidates at a time and can load subsequent pages. This reads directory metadata. A recognized extension cannot guarantee decoding.
7. **Review candidates.** Inspect path, channel, timestamps, existing registration, changed file and clock warnings. Preview first frame shows a JPEG, codec, dimensions and duration when available. Resolve missing mappings. Supply an explicit recording start with offset if needed and confirm clock review when requested.
8. **Register recordings.** Select individual candidates or import-ready entries and register the selection. The browser submits files sequentially, displays progress and stops at the first failure. Earlier successful imports remain. The list is refreshed, so check what was accepted before retrying.
9. **Check registered files.** Reconciliation pages through existing registrations and reports missing files, changed files and records needing review. Missing files keep their catalogue history. Correct the connection or review a replacement before registering again.
10. **Publish connections**, inspect Coverage and play a clip before scheduling analysis. A site can be browsed without a complete graph. Missing links reduce the available association evidence.

There is also a manual **Register recording** form under an assignment. It accepts an external key, 64-character SHA-256 fingerprint, start/end with offsets and clock revision. The normal local playback path also needs verified file metadata. Use discovery for ordinary files.

### What “import” costs

Scanning a folder, registering a file and indexing people are three separate operations. During registration the backend reads the selected file to calculate SHA-256, probes the video stream and duration with PyAV and checks for size or modification changes during inspection. This can involve reading a large amount of data across a share before any AI runs. The archive video stays in place. Identical bytes at different paths can still represent separate catalogue entries.

A current recording revision is split into logical segments at five-minute UTC boundaries, clipped to the actual file. A file from 09:03 to 09:08 with boundaries at 09:05 produces two segments. These are database time ranges and file offsets. The system does not cut two new video files. A revision change allows new work to be distinguished from analysis of the previous version.

**New files need registration.** A background indexing schedule reads the catalogue. Copying tomorrow's files into a folder alone does not register them. Continuous catalogue refresh for a recorder that rolls files all day is an important remaining integration decision.

## Control background processing and storage

### Background indexing in Setup

| Mode | When analysis starts | Practical use |
|---|---|---|
| On demand | The user confirms a search. This is the default with no schedule. | Small student deployment with occasional investigations. |
| Continuous | A schedule queues available finalized segments in chronological order. | Prepare frequently searched cameras in advance. |
| Hybrid | A schedule waits for interactive feature work to clear before queuing more. | Use idle capacity for selected areas. |

Expand **Add a camera schedule**, choose a camera mapped to a local folder, processing mode, start and optional end. An earlier start includes historical material. Blank end keeps the schedule ongoing. Schedule dates use the browser clock. The page shows camera, mode, state, interval, completed jobs, outstanding segments, oldest pending footage and errors.

The API scheduler checks every ten seconds, handling up to 16 schedules per pass with one outstanding segment per schedule. Interactive requests have priority when jobs are claimed. An already running job may finish first. An ongoing schedule can pick up late registrations and revisions behind its cursor. A completed fixed window needs another schedule for later imports.

Pause and Resume change scheduled subscriptions. Remove schedule stops future scheduling and retains cached results. A failed schedule should be resumed after resolving its source or worker error. Zero backlog only describes registered eligible segments. Compare the oldest pending item with the recorder's actual retention window, which SCOUT does not know.

### Storage

[Storage](http://localhost:5176/storage) shows managed usage against the site budget, a progress bar, vector bytes, crop bytes and file count, remaining space or overage, forecast and pending or failed file removals. The forecast needs at least a day of positive growth and uses up to seven days of samples. A missing forecast means there is insufficient evidence for one.

| Policy field | Default | Effect |
|---|---|---|
| Budget in MiB | 10,240 MiB | Target for managed vectors and files. Allowed range is 64 MiB to 1 TiB. |
| Idle days before vector eviction under pressure | 30 | When over budget, older eligible vectors can be removed first. |
| Idle days before crop and analysis expiry | 30 | Once eligible, crops and dependent analysis can expire even below budget. Both age settings allow 1–365 days. |

**Save policy** changes future maintenance. **Run saved cleanup policy** uses the persisted values and reports released bytes, budget status and file errors. Automatic maintenance runs every five minutes. Recent or actively subscribed work, paused requests and running leases can protect data. The target can stay exceeded. Failed file removals are queued for retry.

If only vectors disappear, the worker can rebuild them from retained crops. Full expiry can remove tracks, observations, media and vectors. Reprocessing then requires the original recording. Cleanup is scoped to derived site data and managed files. Recorder retention is independent. The budget excludes database indexes and metadata, transaction logs, backups, models, temporary files and source footage. Free drive space and the Storage number answer different questions.

## Follow a request through the backend

### Components running on the development machine

```mermaid
flowchart TD
    UI[React browser workspace] --> API[FastAPI]
    API --> DB[(PostgreSQL with pgvector)]
    API -->|Discovery and playback| Video[Archive files]
    Worker[Native Python worker] -->|Claim jobs and submit outputs| API
    Worker -->|Read video| Video
    Worker -->|Save selected JPEGs| Cache[Managed media directory]
    API -->|Serve crops and clean up| Cache
    Worker --> Models[Local detection and embedding models]
    Legacy[Legacy React and Streamlit tools] --> API
```

The local [web preview](http://localhost:5176/) proxies API calls to the backend. [Interactive API documentation](http://localhost:8003/docs) lists both generations. Docker Compose provides web, backend, PostgreSQL and the older Streamlit UI. The native worker runs separately. FastAPI starts scheduling and cache maintenance threads during application startup. The health endpoint only confirms the service responds. It does not prove that database queries, the archive, model files or the worker are ready.

The archive host directory is configured through `ARCHIVE_HOST_ROOT`, defaulting to the repository's `archive` directory. Compose mounts it read-only at `/archive`. The native worker translates that path back to its host directory. A valid Windows path in Explorer can still fail if Docker and the worker resolve different roots. The API sees the artifacts directory read-only with a writable area for `artifacts/v2_media`. PostgreSQL persists in a Docker volume. The browser does not need direct filesystem access.

### From a sentence to a ranked result

1. **Interpret.** The browser posts a prompt to the site's search planner. The backend reads the site, locations, cameras and topology and extracts intent, time, scope, appearance, sort and quantity. Coverage and tracklet statistics use existing records. A person plan saves its interpretation and selected model and topology context.
2. **Inspect.** The scheduler checks current recording availability and file metadata, merges covered intervals, calculates gaps, detects overlaps and identifies intersecting segments. It counts compatible completed, already shared and new work. It avoids rehashing every file on every plan.
3. **Estimate.** For each stage it uses up to 50 recent successful attempts at the site with a matching fingerprint, or CPU reference timings if history is missing. It prices the full duration of segments requiring new work. The estimate assumes one worker and excludes queue delay, shared jobs, retrieval and browser rendering.
4. **Submit.** A request key protects against duplicate submission of the same operation. The request subscribes to work identified by segment, stage and processing fingerprint. Two searches for different clothing can share the same image analysis. A cancelled subscriber does not invalidate another search's work.
5. **Claim.** The worker asks the API for an eligible job. Database locks prevent two workers claiming the same ready row at once. A time-limited lease, worker ID, attempt number and renewal keep ownership explicit. A late attempt cannot overwrite a newer one. Failures can retry up to three attempts. Dependent jobs can become blocked. A completed job with zero outputs is valid.
6. **Track.** The worker checks the file signature, opens video with OpenCV and samples roughly two frames per second. The current configuration uses YOLOv8n person detection at input size 640, confidence floor 0.1 and batches of four. ByteTrack links boxes in that camera segment. Fast movement, occlusion and small subjects can cause misses or fragmented tracks.
7. **Select evidence.** The selection settings specify minimum width 16, height 48 and up to three samples per track. The worker records time offsets, boxes and evidence and reopens the video to write selected JPEG crops. A tracked person may have no usable search image.
8. **Encode two kinds of evidence.** Tracking feeds two separate jobs. The semantic CLIP encoder produces a 512-number vector per selected image for text retrieval. CLIP-ReID combines normalized appearance features into a 1,280-number descriptor per eligible track for visual comparison. The two vector types serve different purposes.
9. **Retrieve.** The worker encodes the simplified text into the semantic space, including on cached searches. PostgreSQL uses pgvector cosine distance on compatible evidence belonging to this request. It filters the camera set and exact observation interval, inclusive start and exclusive end. It selects the highest similarity crop per track, breaking ties by quality, then orders and limits the list.
10. **Associate.** The API compares returned tracks across different cameras with usable appearance vectors. It computes appearance and graph-adjusted scores, considers effective periods and clock compatibility and resolves each set into proposed groups. This adds group labels and comparison evidence to the original ranked rows.
11. **Serve.** The browser requests thumbnails separately. Crop access checks request membership and the managed media root. Playback resolves a current recording revision separately. Earlier crops may still exist when the corresponding video has gone offline. Reading results refreshes access timestamps for the request's work.

A five-second search can therefore cause a whole intersecting five-minute segment to be processed and cached. The result query still restricts observations to the reviewed seconds. This is the boundary between the amount of video processed and what is shown.

### Data that persists

SCOUT uses PostgreSQL with the pgvector extension in the same database. There is no separate vector database service to provision in this stack. Alembic migrations 0001–0005 establish the earlier data model. Revisions 0006–0014 add the site archive, jobs, search, schedules and cache lifecycle.

| Information | Main storage | Why it matters |
|---|---|---|
| Building structure | `archive_sites`, `archive_locations`, `archive_cameras` | Resolves names and site time. |
| Recorder access | `archive_sources`, `archive_channel_bindings` | Maps folders and channels to cameras over time. |
| File history | `archive_recordings`, `archive_recording_revisions`, `archive_revision_status`, `archive_source_files` | Separates stable recording references, revisions, availability and file checks. |
| Time partitions | `archive_segments`, `archive_segment_inputs` | Relates processing windows to source offsets. |
| Physical relationships | `archive_topology_revisions` | Stores snapshots of connections used by plans. |
| User intent | `archive_processing_plans`, `archive_processing_requests` | Keeps scope, prompt interpretation, turns and request state. |
| Queue | `archive_feature_work`, `archive_attempts`, `archive_request_work`, `archive_work_dependencies` | Allows retries and sharing across investigations and schedules. |
| Visual evidence | `archive_tracks`, `archive_observations`, `archive_media` | Links detections and media locators to frame and time evidence. |
| Image files | `artifacts/v2_media/<site-id>/…` | Selected JPEG evidence. A database dump alone does not contain these files. |
| Numeric features | `archive_model_versions`, `archive_semantic_vectors`, `archive_appearance_vectors` | Links model identity, preprocessing and dimensions to crops or tracks. |
| Administration | `archive_index_schedules`, `archive_cache_policies`, `archive_cache_samples`, `archive_cache_file_deletions` | Persists schedules, limits, usage history and pending removals. |
| Original recordings | External folder or mounted share | Required for replay and full recomputation. They remain under the recorder's retention policy. |

### Models and future fine-tuning

The worker selects CPU or CUDA through `ARCHIVE_DEVICE`. Auto uses CUDA when available and otherwise CPU. A dedicated GPU was unnecessary for the demonstrated laptop workflow. Forcing CUDA requires a working CUDA environment. The API and worker must agree on model files and identifiers.

There is a path to import a compatible appearance checkpoint through [import_encoder.py](../../scripts/processing/import_encoder.py) with a manifest and file digest. The registered encoder is selected through `ARCHIVE_REID_MODEL`. New plans can reuse compatible tracking and text features while building the new appearance descriptors. Keep the older registration for existing work. Returning to `base` selects the base encoder. A checkpoint with incompatible preprocessing or dimensions needs additional implementation.

Training scripts and dataset tools are separate from the browser. Fine-tuning the appearance encoder targets cross-camera similarity. It does not itself improve the English parser, recover missed detections, fix incorrect clocks or retrain semantic text matching. A new checkpoint still needs comparison on held-out data. See [M11 model switching](../../archive/project-history/architecture/performance.md#switching-the-appearance-encoder) and the [training guide](clipreid_finetuning.md).

## Explore the older recording workflow

These screens matter for the revision because they contain interaction patterns that V2 does not currently expose. Availability depends on an appropriate completed run, its model, source media and supporting worker. The following is a code inventory. The presence of an action in the UI does not establish that the current demo database contains the inputs for it.

### Recording sessions and camera board

- **Legacy recordings** opens the run selector, camera count and run state. It can remember a recording, rename it or reset its name. The empty state offers archive search, video upload, registry and a recording refresh. Busy runs show processing progress. Errors offer recovery.
- **[Upload videos](http://localhost:5176/sessions)** allows new or existing drafts, session name, recording start and time zone. Drag or browse MP4, MOV, AVI or MKV files. The form advertises up to 2 GiB per video. The queue shows sizes, upload progress, validation and errors. Cancel a transfer or remove a queued item. Set camera labels and offsets in seconds relative to session start. Review the draft revision, remove unwanted media, delete an empty draft or start processing.
- **Processing** reports stage progress, camera media and search readiness, worker waiting and failure information. Depending on state, cancel, retry, refresh, open Search people or add another recording. This pipeline works on a session/run. Its checkpoints and person numbers belong to that run.
- **Playback** supports 1, 2, 4 or 8 camera layouts depending on camera count, paging, focus and restore, fullscreen, play/pause, rewind ten seconds, previous/next frame, common timeline, speed and overlays where available. A focused camera can be retried when its video fails. Saved runs without continuous video can use a sampled board. A sampled preview cannot establish what happened between frames.

### Person Search and evidence

| Feature | Operator interaction |
|---|---|
| Recording and number | Choose a completed run. Enter the person number from its overlay or browse the gallery. Changing recordings changes the numbering context. |
| Image query | Paste, drop or choose an image. Select a detected box or the full image and search the crop. Clear the query to return to browsing. |
| Description query | Prepare semantic imagery if needed, monitor indexing, enter text, optionally combine with the last image query or set a known camera and time as an anchor. |
| Gallery | Filter by camera, number of cameras observed and from/to seconds. Include identities without images, clear filters, inspect lower-ranked results and provisional score cutoffs where available. |
| Person detail | Inspect the selected person, recorded observations, appearance history, detections by page, candidate alternatives and predicted journey. Open a camera at the observation or use a sighting as a search anchor. |
| Match review | Compare appearance and topology sorting, original graph and saved revisions. Inspect rank changes, time difference, travel range, map rule, recorded decision, candidate pages and ranking provenance. |
| Developer evidence | Expand original rankings and recorded decisions for debugging. Raw model scores and group labels should be interpreted within their run. |
| Lock person | Keep a selected person in browser session storage while navigating within a run. Unlock or replace the selection. This is a navigation aid and does not train the model or confirm an identity. |

### Journey and map tools

The legacy **Person Map** follows a selected person's camera visits with previous/next, visit order, timing evidence and links into camera playback. It can display a schematic or saved layout. The visit sequence can skip unobserved gaps. Lines between cameras indicate an inferred connection. A person's exact path through blind spots is unknown.

**Export journey** includes an alias, format selection, report preview and download. Formats include printable PDF, PNG path map, CSV and JSON sightings. Compatible video runs and browsers can offer a silent MP4 montage with one still per visit, up to 60 visits. The form asks for permission before including recorded images where supported. SCOUT reports exclude source media. A montage differs from the continuous source recording.

The [legacy Camera Map](http://localhost:5176/map) can show route direction, overlap, graph version, support, observed gap ranges or calibrated information where present. The editor supports dragging or keyboard movement, floor plans in PNG, JPEG, PDF first page or simple SVG up to 6 MiB, and scale from two points of known separation. Direction rules can use an original link, travel link, overlap or blocked path. Preview changes, discard drafts, restore rules, save a revision and reassociate saved tracks. The comparison preserves original results. Saving a legacy layout does not publish a V2 site graph.

### Research and illustrative views

- [Release review](http://localhost:5176/release) exposes run/model selection, registered versions, comparisons where available, recorded performance and a walkthrough for reviewers. It is outside the V2 sidebar.
- The [Streamlit review service](http://localhost:8504/) includes Run explorer, Faculty cases and Offline replay. Run explorer offers Replay, Person search and Performance & topology with galleries, journeys, ranking comparisons, evaluation and topology where data exists. Offline replay uses saved baseline assets. Its availability does not establish offline operation of the full V2 application.
- [Illustrative Person Search](http://localhost:5176/search?demo=1) and [illustrative map](http://localhost:5176/map?demo=1) use example data with a preview banner. Some controls display a pending-development dialog. The research navigation flag is off in the current React source. A mock interaction here should not be counted as an archive capability.

## Assess readiness for 32 cameras

### What a month means

Assume 32 cameras record continuously for 30 days with perfectly aligned five-minute segments, no missing time and one version per file. These calculations illustrate scale. They are not measurements of a customer installation.

| Scope | Video time across cameras | Segments | Three stages if entirely uncached |
|---|---:|---:|---:|
| 3 cameras for 10 minutes | 30 minutes | 6 | 18 jobs |
| 32 cameras for 10 minutes | 320 minutes | 64 | 192 jobs |
| 32 cameras for 24 hours | 768 hours | 9,216 | 27,648 jobs |
| 32 cameras for 30 days | 23,040 hours | 276,480 | 829,440 jobs |

A plan is bounded to 256 cameras, 31 days and 20,000 segments. The segment limit alone excludes a single full-month request in this example. Short files or unaligned boundaries can add segments. Separately, daily browsing rejects days above 20,000 recording rows. With one-minute files, 32 cameras would create 46,080 files per day. A schedule cannot remove this browsing limit.

For this scale, start with the incident time and known location, review neighbouring cameras and widen the search only as needed. Background indexing can help recurring locations if the worker keeps up. A request to inspect the entire month would need smaller scopes or additional orchestration. The current review screen does not provide an automatic month-wide investigation split and merge.

### What has actually been measured

| Existing evidence | Result | Interpretation |
|---|---|---|
| [M8 association](../../archive/project-history/architecture/topology_association.md) | 333 tracklets in one eight-camera minute, 148 met the annotation rule. Appearance linked 11 correct pairs out of 75 proposed. Topology linked 16 correct out of 70. | Pair F1 rose from 0.077 to 0.115. Only 16 of 209 possible positive pairs were recovered with topology. Treat groupings as weak suggestions. This is a development sample. |
| [M11 first search](../../archive/project-history/architecture/performance.md) | One camera, 60 seconds available, fresh worker 74.575 seconds. Repeats 1.348 and 1.137 seconds. | Most time was building features. These timings include API work and polling. |
| M11 cached search | Eight cameras, 24 reused jobs, five runs, median 3.314 seconds. | Excludes browser rendering and downloads. A cached search still has work to do. |
| M11 independent clip | 120 seconds of footage took 98.49 seconds of worker time, peak working set about 1,732 MiB. | Excludes API and database work. The host had 16 GB RAM and a Core i5-13500H. Minimum hardware was not established. |
| M11 retrieval | Exact ranking of 74,800 replicated candidates had a median of 297.23 ms. | An isolated database experiment with repeated data gives limited evidence for a diverse month-long archive. |
| [M14 source simulation](../../archive/project-history/architecture/source_simulator.md) | Eight frame-derived clips copied into 32 folders. Growth, duplicates, replacement, deletion, disconnect, recovery and corruption were exercised. | Demonstrates folder handling. It does not measure inference on 32 independent feeds. |
| [M15 browser evidence](../../archive/project-history/architecture/archive_ui.md) | Chrome displayed eight previews and played a 13-second result clip for Camera 7. | Confirms an earlier local cached workflow. Full operator acceptance, prolonged controls and pressure cleanup remain open. |

**The main accuracy concern is visible in the M8 counts.** Of the 70 links proposed using topology, 54 were incorrect under that evaluation. This comparison evaluates association, separate from the quality of a red jacket text query. A more polished journey screen would still need to communicate uncertainty and make it easy to check the original video.

### Common symptoms

| What the operator sees | First thing to inspect |
|---|---|
| Empty Cameras page | Site, Latest, minute and name filters, then registration and folder mapping. |
| Camera exists but no clips | Check effective assignment dates and whether files were actually registered. |
| The entrance prompt needs clarification | Look for a matching location with assigned cameras. The current SCOUT site has none. |
| Play fails after a recording worked yesterday | Check recorder rotation, permissions, changed signatures, codec and current revision. |
| Search cannot start | Check selected cameras, unsaved edits, plan expiry, zero coverage, overlapping sources and scope limits. |
| Search waits even though the website opens | Check the native worker, its API address, source root and model availability. |
| All jobs finished but results are partial | Compare requested seconds with actual file times and failed or blocked stages. |
| Same person appears multiple times | The list is per track. Occlusion, segment boundaries and different views create separate tracks. |
| No journey or unchanged groups | Check graph revision, eligible candidate pairs, appearance vectors, time evidence and the result limit. |
| An old request has no evidence | Inspect cache expiry and original source retention before attempting to rebuild. |
| Storage stays above budget | Review protected active work, age limits, retained crops and failed file removals. |

## Find the implementation

All site routes below are relative to `/v2/sites/{site}` unless listed with a version prefix. The [running API reference](http://localhost:8003/docs) gives individual methods and request schemas. Some operations are intended for the worker or setup tools and have no standalone screen.

| Area | Code entry points | Route family or responsibility |
|---|---|---|
| Browser entry and navigation | [src.tsx](../../web/src.tsx), [archive.tsx](../../web/archive.tsx), [archive.css](../../web/archive.css) | Selects workspace and routes, renders camera cards, coverage, playback, history, map and storage. |
| Server and services | [main.py](../../app/api/main.py), [Compose](../../docker-compose.yml) | API router registration, background threads, volumes, service boundaries and health. |
| Registry | [registry.tsx](../../web/registry.tsx), [registry.py](../../app/api/registry.py) | `/v2/sites`, locations, cameras, sources, bindings, recordings. |
| Discovery | [API](../../app/api/discovery.py), [file inspection](../../app/storage/discovery.py) | `/sources/{source}/discovery` with capabilities, preview, import and reconcile. |
| Archive review | [archive_review.py](../../app/api/archive_review.py) | `/archive`, `/archive/{revision}/playback`, `/investigations`. |
| Site graph | [topology_config.py](../../app/api/topology_config.py) | `/topology` and `/topology/history`. |
| Prompt and scope | [search-plan.tsx](../../web/search-plan.tsx), [planner](../../app/api/search_plans.py), [parser](../../app/search/prompts.py), [follow-ups](../../app/search/refinement.py) | `/search-plans`, capabilities, saved plan, follow-up and scope edits. |
| Work management | [on_demand.py](../../app/api/on_demand.py), [scheduler.py](../../app/storage/scheduler.py) | `/work-plans`, submission, `/work-requests`, controls and `/v2/processing` leases. |
| AI execution | [worker](../../scripts/processing/archive_worker.py), [processing API](../../app/api/archive_processing.py), [pipeline settings](../../configs/pipeline.yaml) | Tracking, appearance and semantic inputs and outputs, device selection and text encoding. |
| Ranking and association | [archive_search.py](../../app/api/archive_search.py), [pair comparison](../../app/association/archive.py), [scoring](../../app/topology/scoring.py), [group resolution](../../app/association/resolve.py) | Plan submission, `/search-requests/{request}/results`, images, scores and groups. |
| Scheduling and cleanup | [indexing.py](../../app/api/indexing.py), [cache.py](../../app/api/cache.py) | `/indexing-schedules`, schedule actions and tick, `/cache` and cleanup. |
| Persistence and migration | [migrations](../../alembic/versions), [archive operations](../../app/storage/archive.py), [legacy transfer](../../app/storage/archive_transfer.py) | Schema and revision management. The reviewed V1 transfer helper restricts promotion to rehearsal databases. |
| Legacy media and search | [sessions](../../web/sessions.tsx), [playback](../../web/playback.tsx), [gallery](../../web/detections.tsx), [evidence](../../web/evidence.tsx), [story](../../web/story.tsx) | `/v1/sessions`, `/v1/runs`, playback, tracks, identities, image and semantic search. |
| Legacy review | [match review](../../web/match-review.tsx), [map editor](../../web/map-editor.tsx), [person map](../../web/person-map.tsx), [exports](../../web/journey-export.tsx), [Streamlit](../../app/ui/streamlit_app.py) | Run rankings, graph revisions, reassociation, visit presentation, reports and research views. |
| Development tools | [dataset scripts](../../scripts/data), [training](../../scripts/training), [processing](../../scripts/processing), [evaluation](../../scripts/evaluation), [test suite](../../tests) | Dataset inspection and preservation, GPU training preparation, checkpoint import, benchmarks, fault simulation and evaluation. |

The [milestone index](../architecture/archive_platform_delivery_guide.md) records how the software evolved. The [blueprint](../architecture/archive_platform_blueprint.md) describes intended scope. Earlier milestone notes sometimes refer to a later milestone as future work. Use the code paths above for current behaviour.

M15 covers the local archive workspace. M16 still needs packaging, permissions, offline operation and recovery. M17 still needs controlled V2 evaluation. The current stack assumes trusted local use. Selecting a site changes the workspace context. It does not enforce user roles or access permissions.

## Record revision decisions

My recommendation is to review one complete investigation before deciding which screens to keep. The biggest product decisions concern what the building can supply, how the operator starts a search and how much evidence they need before accepting a journey. The questions below are suggestions for the revision, separate from implemented features.

| ID | Current behaviour | Decision for the next version |
|---|---|---|
| R1 | Cameras opens on recorded stills. | Should the operator land on footage, a search box or recent investigations? |
| R2 | Camera and minute filters do not carry into Search. | Should selecting an interval offer a prefilled search or selection of a person directly from the frame? |
| R3 | Setup requires folder mappings, clock fields, assignments and manual imports. | Which tasks belong to the installer? How should new files be discovered after installation? |
| R4 | A vendor web login alone cannot supply video. | Which source can the first real pilot actually provide? What should the product offer with exports only? |
| R5 | Archive search is English text first. Image and ID tools are in legacy screens. | Which inputs must be together in one investigation? |
| R6 | Coverage, completed analysis and match quality appear in different places. | Which warnings should always remain visible above results? |
| R7 | Relationships are listed as cards. Legacy floor-plan tools are separate. | Would a floor plan, an editable graph or a simple connection list help setup and review most? |
| R8 | Results show crops, scores, IDs, suggested journeys and short clips. | Should operators be able to compare two clips, accept or reject links and correct a journey? |
| R9 | History depends on retained cache and source files. | Which evidence, notes or exports must be preserved separately, and for how long? |
| R10 | Setup and Storage share the operator navigation. | Who should see administration, change retention, publish topology or export material? |
| R11 | A large scope can exceed the segment limit or worker capacity. | What wait is acceptable, and should the product propose narrower scopes or process multiple batches? |
| R12 | The project has two overlapping interface generations. | Which legacy tools should move into the archive workflow, remain research-only or be retired? |

For feedback, copy a row below for each change. A rough description of the desired behaviour is enough to begin.

| Screen or ID | What I was trying to do | What confused me | What I want instead | Priority |
|---|---|---|---|---|
| R2 example | Investigate a particular camera at 12:40 | Search forgot my selection | Carry the camera and minute into an editable proposal | High |
| | | | | |

