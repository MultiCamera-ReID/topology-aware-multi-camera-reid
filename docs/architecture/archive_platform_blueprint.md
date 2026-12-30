# V2 project blueprint

**Topology-Aware Multi-Camera Person Re-Identification Framework**

Design baseline for `projectV2` at `a34c15a`. This document specifies proposed behaviour and acceptance tests. Hardware figures are planning assumptions. Record measured results with the build, model, dataset and machine used.

## 1. Product and research objectives

An operator with an ordinary Windows computer should be able to connect permitted recordings, ask a question, see the cost of answering it, review progressively available evidence and resume later. Start with the existing eight-camera recordings. Use a 32-camera building with a rolling 30-day archive as the design scenario.

The primary research question is whether physical connectivity and travel time improve cross-camera association over appearance alone. Separately measure the cost of indexing on demand, the benefit of cache reuse and the effect of incomplete coverage. A map alone cannot demonstrate better Re-ID.

| Decision | V2 default |
|---|---|
| Deployment | Local browser, FastAPI, PostgreSQL with pgvector and a native worker on one computer. CPU support is required, GPU acceleration optional. |
| Indexing | On demand by default. [M12](../../archive/project-history/architecture/continuous_archive_indexing.md) adds optional continuous and hybrid processing of registered recordings per camera. |
| Storage | Keep original recordings at their source where possible. Cache derived media locally and vectors in PostgreSQL. |
| Processing unit | Five-minute logical intervals, configurable and aligned to UTC. Preserve exact requested playback boundaries. |
| Access | Local-only by default. Apply site, camera and operation permissions before returning metadata, media or results. |
| Search | Structured filters and natural language share a validated request. Support reference images and selected observations. |

## 2. Installation and first investigation

1. Check CPU runtime, available memory, disk, decoder support, database readiness and installed model files. Offer a CPU profile if GPU checks fail. Local operation requires installed weights and an accessible local source.
2. Ask how the operator currently views playback. A web viewer login alone establishes no programmatic archive access. Ask the installer for a supported read-only recording interface or exported test clip. Report history, live access, export and playback capabilities separately.
3. Start with manual exports, local folders and mounted network shares. Register a root, time zone and path template such as `{camera}/{YYYY-MM-DD}/{HH-mm-ss}.mp4`. Preview parsed camera, date, duration and first frame. Require confirmation for ambiguous matches. Ignore unrelated folders.
4. Map channels to permanent cameras, assign location aliases and verify offsets against a common event. Store raw and corrected times. Draw the physical layout, record overlaps and connections, then publish a numbered revision.
5. Catalogue available intervals and gaps without running inference. Check readability on representative samples. Show cache budget, retention and indexing mode. A user may switch modes later without losing compatible work.
6. For “Show people wearing blue near the library yesterday from 2 to 3”, resolve the site date and confirm AM/PM when ambiguous. Show proposed cameras, excluded areas, available footage, cached minutes, missing work and estimated runtime. Let the user edit the scope before submission.
7. Show partial results with coverage, cancellation and resume controls. Open source playback at the observation timestamp. Preserve the query, scope, versions, evidence and reviewer decisions when saving a case.

If three selected cameras cover one hour each, the cold workload is three camera-hours versus 32 for exhaustive campus coverage. A repeat with compatible features needs no new decoding. Extending the end by 15 minutes adds 45 camera-minutes. These figures assume complete aligned recordings. Report evidence missed outside the proposed scope in evaluation.

## 3. Service boundaries

```mermaid
flowchart TD
    Sources[Exports, shares, recorder adapters] --> Catalogue[Recording catalogue]
    UI[React search and review] --> API[FastAPI]
    API --> Planner[Validated scope and cost estimate]
    Graph[Versioned site topology] --> Planner
    Catalogue --> Planner
    Planner --> Cache[Coverage and feature registry]
    Cache -->|Missing work| Queue[Persistent jobs]
    Queue --> Worker[Decode, track, encode]
    Worker --> Store[(PostgreSQL and local media)]
    Store --> Cache
    Cache -->|Ready intervals| Search[Retrieval and association]
    Graph --> Search
    Search --> API
```

- Connectors expose capability discovery, channel listing, recording intervals, bounded reads, preview and health where supported. Store credential references outside application records. Resolve opaque media IDs server-side within authorised roots.
- Add vendor SDK, ONVIF, live stream and object storage adapters only after capability tests. Live-only access starts coverage from connection time. A viewer with export only uses manual import. Report unsupported codecs and gaps explicitly.
- The API owns permissions, transactions, request validation and playback. Workers lease work through the API and write temporary output per attempt. Closing a browser detaches the viewer. Stopping the local service suspends progress.
- Keep the [existing session workflow](../guides/recording_sessions.md) and research runs available during migration. The archive planner is a new caller of shared processing stages.

## 4. Data model and ownership

| Proposed records | Keys and invariants |
|---|---|
| sites, locations, aliases | Site time zone, flexible parent hierarchy, unique aliases within their declared scope or prompt for disambiguation |
| cameras, sources, channel mappings | Stable camera ID, external channel ID, effective dates, capability snapshot and clock revision. One camera can have multiple sources. |
| recordings, revisions | Source reference, immutable content revision, camera, codec, time base and UTC interval. Detect replacement at the same path. |
| segments, feature coverage | Recording revision, logical interval, stage and compatibility fingerprint uniquely identify reusable work. Track gaps independently. |
| jobs, attempts, subscribers | Unique logical work key, lease owner, expiry, checkpoint, attempt number and requesting searches |
| tracklets, observations | Camera-local key, bounded timestamps, segment references, source frame or presentation timestamp and selected media references |
| models, embeddings | Encoder, weights, preprocessing, dimension, metric and observation or track reference. Separate incompatible vector spaces. |
| topology revisions, edges | Site, effective period, direction, overlap, timing evidence, provenance and uncertainty |
| searches, cases, associations, reviews | Immutable scope snapshot, evidence IDs, algorithm and map revisions, scores, review history and superseded result links |
| media, audit events | Managed paths, size, expiry, retention exceptions and user actions including playback and export |

Use UTC half-open intervals `[start, end)` and present local time with offset. Prefer recorder metadata, then confirmed filename templates. Flag unknown time, drift and conflicting sources. Never infer recording time solely from file modification time.

## 5. Indexing and recovery contract

1. Intersect confirmed scope with permissions and available recordings. Deduplicate overlapping sources by provenance. Split at recording boundaries and logical five-minute boundaries. A 10:12–10:37 request can reuse 10:10–10:40 segments. Filter results to the requested interval.
2. Plan dependencies by feature. Browse uses metadata. Visual features reuse compatible tracking and crops. A new semantic encoder invalidates its own embeddings. A changed map invalidates dependent associations. Changed source content invalidates all derived stages for that revision.
3. Maintain independent states for recording availability and analysis. Distinguish unavailable, unprocessed, queued, running, partial, failed, indexed-empty and indexed-with-observations. An empty successful segment is cacheable.
4. Deduplicate concurrent requests with a unique job key. Subscribers share work. Cancel detaches one subscriber. Stop unneeded jobs at checkpoints. Pause preserves completed segments. Renew leases and reject stale attempt commits after reassignment.
5. Decode with bounded boundary context or a saved tracker checkpoint. Reconcile adjacent tracks using shared observations. Assign each observation to one owning segment and prevent double counts. Record discontinuities at gaps.
6. Write media under unique attempt paths, validate and publish files before committing feature rows and coverage together. Reclaim unreferenced files after a grace period. Retry interrupted work idempotently. A failed stage cannot mark a segment complete.
7. Continuous mode enqueues newly finalised intervals and optional historical backfill. Prioritise interactive work with bounded background capacity. Show backlog and expiration risk. Changing modes stops future scheduling as appropriate.

## 6. Topology-aware association

Use the graph twice. First resolve phrases such as “near the library” into an editable set of permitted cameras. Then evaluate candidate tracklet pairs using the physical relationships between cameras. Keep the two effects measurable independently.

For each candidate record appearance similarity, directed connectivity, observed time difference, plausible travel time, overlap, clock quality and missing coverage. Use calibrated transition evidence where available. An overlapping view can observe the same event simultaneously. A missing intermediate recording leaves uncertainty. Unknown links and unreliable clocks contribute neutral evidence. Fall back to appearance-only ranking when contextual evidence is unavailable.

Reuse [topology scoring](../../app/topology/scoring.py) and [association resolution](../../app/association/resolve.py) after establishing baseline behaviour. Fit weights on development examples only. Store the score components and configuration version. Show a ranking score, never an uncalibrated identity probability. Retain bounded candidate evidence and reviewed links. Enable exhaustive comparison logs explicitly for experiments.

Example acceptance case: two similarly dressed participants appear in separated buildings almost simultaneously. With verified clocks and travel information the implausible link should rank lower. Remove the clock evidence and verify the timing penalty disappears. Add a recording gap and verify the UI distinguishes missing evidence from a negative observation.

When users expand scope, reuse observations and produce a new investigation result revision. Preserve earlier groupings and reviewer decisions. Never silently convert a candidate into a permanent person identity.

## 7. Prompt contract and capability roadmap

Parse intent, subject, attributes, reference media, action, relation, location, dates, exclusions, quantities, sort and output. Resolve aliases and relative times against the site's clock. A language model may propose fields. The backend validates them and chooses supported operations. Every prompt produces a plan, clarification, availability report or explicit capability limitation.

| Prompt family | Example | Required behaviour |
|---|---|---|
| Appearance, image, selected observation | “Blue shirt” or a selected crop | Validate reference, model compatibility and scope |
| Time, location, spatial, combined | “Near reception yesterday after lunch” | Resolve schedule and neighbours, confirm uncertain fields |
| Coverage and system | “Which cameras were unavailable?” | Read catalogue and health data without inference |
| Follow-ups, exclusions, sorting | “Exclude the lobby and show the earliest ten” | Revise prior plan and show changed scope |
| Ambiguous or broad | “Find something suspicious” | Ask for observable criteria, date and scope before costly work |
| Conversational refinement | “Also include the east wing and show the earliest five” | Preserve turn history, carry unchanged scope, and require review of a new plan |
| Objects and interactions | “A bag left behind” | Require object tracking and persistence evidence |
| Activities and events | “Someone fell on the stairs” | Require validated temporal models and supporting clips |
| Counting and comparisons | “Which entrance was busiest?” | Define entries versus occupancy, remove overlap duplicates and expose gaps |

Deliver appearance, reference, time, spatial, combined, coverage and clarification flows first. Add English conversational refinement, then validated object, event, activity and counting modules. Multilingual parsing is outside the current project scope. A still-image match alone cannot confirm a temporal event.

## 8. Proposed API and screens

Keep existing `/v1/runs` clients operational. The following routes are proposed under `/v2`.

| Method and path | Contract |
|---|---|
| POST /sources/test, POST /sources | Validate adapter and return capabilities, then save confirmed mappings |
| GET /cameras, GET /coverage | Filter by site, intervals and permissions. Return source and feature states separately. |
| POST /sites/{id}/topology | Publish against an expected revision. Reject conflicting edits. |
| POST /searches/plan | Return interpreted fields, clarifications, scope, cache hits, missing minutes, cost range and expiring plan ID |
| POST /searches | Accept confirmed plan ID and idempotency key. Recheck permissions and revisions. Return 202 and search ID. |
| GET /searches/{id}, GET /searches/{id}/results | Progress, gaps, failures, revision and cursor-paginated evidence |
| POST /searches/{id}/actions | Pause, resume, cancel or expand with a new confirmed plan |
| GET /recordings/{id}/playback | Recheck access and availability, seek within permitted media |
| POST /cases/{id}/reviews | Store decision, evidence revision, reviewer and timestamp |

Use 403 for denied actions, 409 for stale plans or revisions and 422 for invalid fields. Keep secret values and raw credentials out of responses and logs.

React screens cover setup, camera map, coverage calendar, search and estimate, processing history, result review with playback, and storage administration. Label provisional results and distinguish incomplete coverage from zero matches.

## 9. Storage, retrieval and operations

Start with the current 1,280-dimensional appearance and 512-dimensional semantic vectors. One float32 appearance plus three semantic vectors uses 11,264 raw bytes per tracklet. Three 30 KB crops add 90 KB. Measure actual table, index, media, log and scratch growth separately. Avoid storing every frame or rejected pair by default.

Index camera and time first. Use exact similarity for selective scopes. Benchmark bounded HNSW retrieval and full-precision reranking against exact results before enabling it. Check filtered recall and candidate starvation. Consider half-precision indexes and time partitions only when measurements justify them.

Set configurable cache size and idle expiry. Evict unprotected, least recently used features first. Invalidate coverage on eviction. Confirm source expiration separately from network outages. Never delete original recordings during cleanup. Keep saved evidence subject to explicit retention rules.

Back up configuration, database and protected media to independent storage. Test restoration and reconcile missing media before marking results available. Monitor disk headroom, queue age, throughput, failed segments and database latency. Pause low-priority work before exhausting space.

## 10. Migration and delivery gates

Start with a database backup and restore rehearsal. Add tables via Alembic alongside existing run-scoped records. Import compatible runs through a resumable mapping keyed by legacy run and track IDs. Require confirmed camera mapping, absolute timestamps, recording provenance and compatible models before advertising reusable coverage. Keep ambiguous runs accessible through V1. Compare counts, timestamps, playback and rankings before switching the UI. Roll back by disabling V2 scheduling and routing users to V1. Keep new data for reconciliation.

| Stage | Acceptance gate |
|---|---|
| M0–M2 baseline, schema, registry | Capture current metrics, migrate a copy twice without duplicates and register eight recordings without duplicating files |
| M3–M4 discovery and topology | Verify two folder layouts, renamed cameras, overlapping views, time corrections and map revisions |
| M5 indexing | Cold, warm and overlapping searches execute only required stages. Interrupt, retry and share jobs without duplicate results. |
| M6–M8 prompt, retrieval, association | Confirm scope, show partial coverage, verify playback and compare appearance versus topology on identical observations |
| M9–M10 extended prompts | Validate each capability against labelled examples, including unsupported and ambiguous requests |
| M11–M13 performance and lifecycle | Demonstrate CPU-only operation, mode switching, eviction, restart and recovery from full storage |
| M14–M17 simulator, UI, deployment, evaluation | Complete a clean-machine walkthrough, test permissions and restore, publish measured limits and pilot compatibility |

Use the eight original recordings for correctness from M0 onward. Simulate growing folders, missing clips, duplicates, replacements and disconnects. Replaying them as 32 channels tests load only. A commercial recorder needs a separate compatibility test.

## 11. Evaluation and release evidence

- Freeze held-out identities and annotated intervals. Compare appearance only, time only added to appearance, spatial context added to appearance, and both together. Hold observations, candidate scope and encoder constant. Report precision, recall, F1, IDF1 and false links with denominators.
- Separately compare exhaustive, manually scoped and topology-suggested searches. Report camera-minutes processed, missed relevant observations and end-to-end recall. Repeat with missing recordings, incorrect clocks and incomplete maps.
- Compare cold, warm, overlapping and continuous runs. Measure decode minutes, time to first and final result, p95 latency, cache hits, peak RAM, CPU/GPU usage and bytes per camera-hour. Verify that a fully compatible warm query schedules zero new inference.
- At 32 cameras and 30 days the archive contains 23,040 camera-hours. Estimate elapsed time from missing camera-hours divided by measured aggregate throughput. Continuous mode needs sustained capacity above 32 camera-hours per wall-clock hour to drain backlog. Benchmark before promising hardware capacity.
- Record commit, dataset split, model fingerprints, graph revision, hardware, failures and limitations. Report negative findings. Claim topology benefits only when the controlled experiments support them.
