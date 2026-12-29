# R11 — Operator reliability and Search correctness

**Proposed implementation plan · 29 December 2026 · projectV2**
Start with **R11a**. Finish R11a–h before the combined R9h and R10k local acceptance run. M16 follows both recorded passes. M17 remains the final model fine-tuning and evaluation stage.

[Main roadmap](V2_REVISED_IMPLEMENTATION_PLAN.md) · [R10 acceptance](V2_R10_IMPLEMENTATION_PLAN.md) · [Owner edits](../guides/EDIT.md) · [Search audit](../guides/SEARCH_PROMPT_AUDIT.md)

## What the operator should experience

If an operator types “Red jacket and blue jeans on Camera 7 from 12:55:00 to 12:55:10 on 25 December 2026”, the review shows Camera 7, the site's local date, a ten-second interval and both garment descriptions. The application reports how much of those ten seconds is searchable. It searches only that intersection. A conflicting picker value opens a choice. An unknown camera opens a correction. Missing coverage opens a coverage explanation. None of these cases can silently become an all-camera or all-day search.

## Baseline and release order

The audit used R10j commit `6a36f3d` plus local changes. Record the actual diff, frontend build, API version, migration, access mode, worker roles, model fingerprints and site fixture before reproducing it. Preserve the pending sidebar, picker, browser tests and both review documents. Keep their checkpoints separate from implementation. Actual browser zoom at 200% remains a manual check until observed. A smaller viewport gives separate layout evidence.

| Recorded baseline | Pass | Partial | Fail | Interpretation |
|---|---:|---:|---:|---|
| 165 standalone prompts | 61 | 34 | 70 | 155 planned, one planning HTTP 500 and nine client or recovery cases |
| 20 conversations | 2 | 5 | 13 | Preserve missing follow-up controls as failures. Distinguish attempted turns from turns sent to the server |
| 62 submitted searches | 62 retrieved | — | 0 retrieval failures | Completion alone says nothing about correct scope or identity |

Use the audit as a frozen baseline. Its overlapping defect counts cannot be added to calculate unique failures. The 12 OBS checks are operator observations. A matching camera and time may still contain a different person. Keep retrieval quality separate from availability, timing and parser correctness.

| Stage | Depends on | Deliverable and exit decision |
|---|---|---|
| R11a | R10j working tree | Reliable startup and explicit site access on both fresh and upgraded installations |
| R11b | a | Usable playback, controls and evidence across the seven tabs |
| R11c | a, b | Shared interpretation contract and exact camera/location resolution |
| R11d | c | Time parsing, conflicts and review consistency |
| R11e | c, d | Paired appearance phrases and an indexed retrieval comparison |
| R11f | c–e | Supported, reduced and unavailable requests handled explicitly |
| R11g | d–f | Ranking, statistics and recoverable conversations |
| R11h | a–g | Repeatable baseline comparison and a candidate for R9h/R10k |

Work in this order. Give each stage a focused regression, implementation, evidence entry and separate commit. Keep application and test changes together. Record any failure with a reproducible case, owner and retest condition. Do not mark a dependent stage passed on a simulated result when its gate requires live execution.

## Edit traceability

Each edit has one owning stage. Use the complete related-case lists and acceptance wording in EDIT.md alongside these representative checks. SEARCH and CONV numbers refer to the audit. UI-only findings use the operator walkthrough.

| Edit | Stage | Main change surface | Required proof |
|---|---|---|---|
| EDIT-041 | a | Archive shell, workspace, map and journey storage | Denied storage still permits startup, map edit and lock |
| EDIT-042 | a | Registry, migration 0030 and deployment | Legacy upgrade, explicit classification, standard picker and restricted deep link |
| EDIT-043 | b | Play footage and media delivery | Camera 2 at 12:45:00 decodes within two seconds and permits frame selection |
| EDIT-044 | d | Prompt and picker reconciliation | Nine conflict probes, SEARCH-015/024/076, explicit All cameras |
| EDIT-045 | b | Shared formatters, landmarks, cleanup and exports | One active main landmark, clean separators and accessible action names |
| EDIT-046 | b | Coverage, site picker, Setup | Small positive coverage, usable controls and 390 px alignment |
| EDIT-047 | b | Search clarification and photo selection | Audit §2.7, one date action and correct overlapping crop |
| EDIT-048 | b | Journey loading, evidence and export | Slow load, low resolution, expired image and duplicate camera labels |
| EDIT-049 | c | Camera resolver and effective scope | SEARCH-079–082, 087–088, 165 and CONV-001 |
| EDIT-050 | c | Empty location handling | SEARCH-085 returns clarification without creating work |
| EDIT-051 | c | Location exclusion | SEARCH-086 excludes Staircase throughout retrieval |
| EDIT-052 | c | Place recognition | SEARCH-001/010/043/048/059 and CONV-007 |
| EDIT-053 | d | Clock grammar and time boundaries | SEARCH-057/063/064/069–072 and CONV-004 |
| EDIT-054 | e | Attributes, text query and embedding reuse | SEARCH-030/031, 035/036 and OBS-01–12 |
| EDIT-055 | f | Partial person requests | SEARCH-002/027/111/152 and CONV-002 |
| EDIT-056 | f | Unsupported requests | SEARCH-112/119/136–139/148 and CONV-009 |
| EDIT-057 | g | Sort, limits, duplicates and statistics | SEARCH-123/124/126/129/131–133 and four sorting/count probes |
| EDIT-058 | g | Follow-ups, History and Back | Every CONV-001–020, especially 003, 004 and 007 |

## One interpretation from prompt to results

**Architecture decision.** Extend the local English parser with typed fields, bounded vocabulary normalization and explicit validation. Reuse the existing planner and indexed-only retrieval. A longer collection of whole-prompt exceptions would leave conflicts between time, camera and clothing rules unresolved. A local language model would introduce memory, latency and evaluation costs on the same CPU used for indexing. Reconsider a hybrid extractor only after measuring remaining unsupported paraphrases on unseen examples. Any future extractor must feed the same deterministic validator. No cloud API, extra model or vector database is required for R11.

### Proposed internal contract

Keep the existing wire fields and introduce an additive, versioned interpretation in `archive_processing_plans.interpretation`. Keep the validated execution scope in the existing `scope`. The following is an illustrative reviewed request, with a placeholder for the registered UUID. Existing response envelopes remain authoritative.

```json
{
  "interpretation_version": 2,
  "intent": "person_search",
  "input_mode": "text",
  "time": {
    "zone": "Asia/Kolkata",
    "start": "2026-12-25T07:25:00Z",
    "end": "2026-12-25T07:25:10Z",
    "source": "prompt"
  },
  "camera_scope": {
    "included_camera_ids": ["<camera-7-uuid>"],
    "excluded_camera_ids": [],
    "source": "prompt"
  },
  "appearance": [
    {"garment": "jacket", "color": "red"},
    {"garment": "jeans", "color": "blue"}
  ],
  "unsupported": [],
  "conflicts": [],
  "sort": "relevance",
  "limit": 20
}
```

- **Parse once.** In `app/search/prompts.py`, record recognized spans, alternatives, negations and unconsumed meaningful clauses. Resolve known cameras, places and times before generic preposition rules. Preserve original text for display. Never infer an identity from a description.
- **Merge explicitly.** In `app/search/refinement.py`, represent keep, add, replace and remove separately. Preserve source per field (prompt, picker, Coverage, inherited or confirmed choice). Intersect compatible constraints. Ask before replacing conflicting ones. Unknown, explicitly empty and unspecified scopes are different states.
- **Validate server-side.** In `app/api/search_plans.py`, share the resolver across `plan_prompt`, `refine_prompt` and `revise_scope`. Check the authorized site, current registry, source bounds, map preference, photo revision, capability and index coverage. Use half-open UTC intervals internally. Preserve both requested and searchable intervals. Apply exclusions after map expansion. A requested route must preserve order and travel constraints or ask for clarification.
- **Review and submit.** Keep clarification and unsupported responses usable without a plan ID. Render the backend's resolved fields, missing coverage and limitations in `web/search-plan.tsx`. Mirror the existing execution flag and preview permission. Any unresolved requirement disables submission. Each material change invalidates the old review. Submit the reviewed plan ID once. Recheck scope, expiry, photo and map versions in `app/api/archive_search.py`. Return a recoverable conflict for stale plans. Never silently replan a submitted request.
- **Retrieve and replay.** Restrict both appearance and text candidates before ranking. Preserve the original map revision and evidence in History and journey replay. Keep photos transient under existing expiry rules. Never store raw photos or bearer references in the contract, browser storage, URLs or test reports.
- **Compatibility.** Read older plans without version 2 using the existing fields. Keep saved results replayable. If an old unsubmitted plan lacks enough information to enforce scope, require a fresh review. Prefer additive fields and optional request properties. Deploy paired API/UI builds and test old clients. No new schema is planned beyond existing migration 0030. No archive reindex is planned.

## Implementation stages

### R11a — Browser stability and site access

**First task.** Add a failing Edge regression that denies both storage getters before page load. Open the root and an explicit authorized site. Switch tabs, collapse and expand the sidebar, edit a map connection, lock a result and return from History. Repeat with only one store denied and with writes failing after successful reads.

1. Audit `web/archive.tsx`, `web/workspace-active.ts`, `web/topology-map.tsx` and all draft/reference consumers. Guard access to the storage object itself as well as reads, parsing, writes and removal. Use session-memory fallback scoped to the current site. Discard it on confirmed site switch or session end. Explain temporary persistence loss once. Cancelled switches retain drafts.
2. Inventory authorized site UUIDs and classifications. Rehearse backup, restore and 0029 → 0030 on a disposable clone. Legacy rows default to standard. Use `scripts/data/classify_site.py` with explicit UUIDs and reviewed kinds. Never classify by name. Confirm operator mode with `ARCHIVE_ALLOW_TEST_SITES=0` after administration. Verify `app/api/main.py`, `app/api/registry.py` and site-owned resource routes.
3. Verify the deployed frontend and API together. Check the operator response header, picker, restricted deep links and direct access. API denial returns 403. The UI explains the restriction and offers a clean site selection. No fallback into another site's investigation. Record primary deployment separately and obtain approval before modifying owner data or classifications. Keep the deployment item open until verified there.

**Exit.** Zero uncaught storage errors or cross-site evidence. Actual 200% browser zoom and a short desktop must retain access to navigation and controls. Test mobile touch, keyboard picker, unsaved switch cancellation and Back. **Recovery.** Restore the recorded classifications and matching backup/build on the rehearsal installation. A schema downgrade discards classification metadata. Keep a pre-change inventory.

**R11a verification evidence (2026-12-29; committed after `6a9bce7`; prior commits `ce0ef33`, `6a9bce7`).**
- **Browser storage reliability (`EDIT-041`):** Added [web/browser-storage.ts](../../web/browser-storage.ts) with getter/read/write/remove/enumeration/JSON guards, preserved tombstones across `clearStoragePrefix`, pending-prefix reconciliation (`syncPending`) on recovery, session write mirror fallback (`sessionValues`), and site-scoped in-memory session fallback across `web/archive.tsx`, `web/workspace-active.ts`, `web/topology-map.tsx`, `web/search-plan.tsx`, `web/registry.tsx`, `web/recording-picker.tsx`, `web/person-lock.tsx`, `web/camera-graph.tsx`, and `web/src.tsx`, plus a single dismissible persistence-unavailable notice. Verified `scripts/processing/r11a_storage_recovery_browser.py` (`case1` failed-remove -> outage -> `clearStoragePrefix` -> recovery, un-enumerated unseen keys/map drafts, outage write preservation, failed enumeration/reads, repeated site switches — all PASS) and `scripts/processing/r11a_storage_browser.py` (`both_blocked`, `local_blocked`, `session_blocked`, `write_failed`, `site_switch_isolation`, `malformed_values`, `ui_lock_recovery` — all PASS) against `http://127.0.0.1:5178`.
- **Site access & isolated `0030` rehearsal (`EDIT-042`):** Added explicit `ARCHIVE_ALLOW_TEST_SITES=0` defaults in `docker-compose.yml` and `.env.example`, plus `403`/`404` `"Choose an authorized site"` recovery link in `web/archive.tsx`. Rehearsed fresh `alembic upgrade head` (`0030`), `0029` rollback, and re-upgrade on disposable `test_r11a_fresh`, and `0029 -> 0030` (all 15 legacy rows defaulted to `'standard'`), `0029` downgrade, and re-upgrade on cloned `test_r11a_qa`, followed by explicit UUID classification via `scripts/data/classify_site.py`. Verified `npm --prefix web run build`, `pytest tests/unit` (`180 passed, 3 skipped`, including 85-route OpenAPI `403` check in `tests/unit/test_site_access.py`), `RUN_DB_INTEGRATION=1 pytest tests/integration/test_site_classification.py tests/integration/test_indexing_progress.py` (`3 passed`), and Edge Playwright regressions (`r11a_storage_recovery_browser.py`, `r11a_storage_browser.py`, `r11a_access_browser.py`, `r8a_browser.py`, `sidebar_map_browser.py`, `setup_timing_browser.py` — all PASS against isolated operator preview `http://127.0.0.1:5178`).
- **Pending / environment limitations:** Interactive `/browser` Chrome DevTools MCP and actual browser-chrome 200% zoom remain Pending for manual verification (`DevToolsActivePort` missing on host Chrome, and Chrome DevTools MCP exposes no dedicated browser-zoom API; viewport resizing is not substituted for actual zoom). Primary database `personreid_r0` (`127.0.0.1:55441`) and preview `http://127.0.0.1:5177` remain untouched at migration `0029` awaiting explicit owner deployment of `0030` and primary site classifications. Next stage (`R11b`) awaits authorization.

### R11b — Playback and evidence

- Trace `web/archive.tsx` Play footage, `web/camera-wall.tsx`, `web/paused-frame.tsx` and the playback endpoint. Measure click, first byte, metadata, seek, first decoded frame and play rejection. Check range handling, codec, offsets and competing wall decoders before choosing a fix. Keep exact camera/time and a visible retry. Enable Find this person only for a decoded paused frame.
- Run five cold and five warm opens of Camera 2 at 12:45:00 on the local fixture. Record individual times, median and worst. Require readyState ≥ 2 and positive video width in under two seconds for the reference case. Verify play, pause, crop and return without shifting time. Exercise missing footage and slow delivery.
- Apply `web/ui-format.ts` to remaining Setup, map, paused-frame, report and export labels. Preserve precision for boundaries. Fix accidental question-mark separators. Expose one main landmark across mounted tabs, preserve work and make Preview cleanup match its accessible name. Test keyboard, screen reader labels and printed output.
- In Coverage and Setup, make buttons discoverable, show positive fractions below 1% as “<1% searchable”, retain true zero and show 100% only at completion. Check the right-aligned picker chevron, bulk buttons and wrapping at 390 px.
- In `web/photo-picker.tsx` and Search, remove the duplicate date action, align confirmation wording and keep a visible numbered fallback for overlaps. On Camera 0 at 12:42:13.100 compare the selected box, expanded preview and submitted crop by pointer, touch and keyboard. A click must never submit a neighbouring person.
- In `web/journey-review.tsx` and `web/archive-journey-report.tsx`, show loading immediately, distinguish loaded crops below 48 px from missing or expired evidence, and disambiguate camera names with location or short ID in diagrams. Inspect actual PNG and print/PDF output.

**Exit.** Pass all six rows in the traceability table across desktop and narrow screens. Restore prior UI components individually if needed. Preserve stored decisions, video URLs and offsets.

### R11c — Camera and place scope

Start by extending `tests/unit/test_prompt_planning.py` and testing the API with eight cameras, Camera 0 at Staircase, an empty location, two ambiguous names and a second site. The current `_locations` path and manual camera review need one resolution rule.

1. Resolve whole registered names and unambiguous aliases such as Camera 0, cam 2 and cam_7 against the site's registry. Never treat a number as a list position. Preserve zero. Resolve Camera 1 independently of Camera 10. Prompt for ambiguous or unknown names, including Camera 99. Lists use union. Explicit exclusions subtract from the allowed set. Distinguish “outside Staircase” from a registered location named “Outside Staircase”.
2. For an explicitly empty location, return HTTP 200 with clarification, disabled execution and “No cameras are assigned to R2 demo entrance. Choose another location or assign cameras in Setup.” Keep Coverage-origin bounds. Before building a processing preview, stop on an empty intersection. Preserve explicit All cameras as a positive choice.
3. Reserve camera, time, appearance and action phrases before matching free-form locations. Test “in dark jacket”, “in a navy jumper at noon”, typos and genuinely unknown places. Validate near/from/to against the active revision. Explain missing map support and avoid widening a route to unconstrained search.

**Exit.** Camera 7 from 12:54 PM to 12:56 PM on 25 Dec returns only Camera 7 evidence. Outside Staircase resolves to cameras 1–7 on the fixture. Assert exact ID sets in review, persisted scope, submission, statistics and returned rows. Test exclusions after expansion, manual edits and a stale map switch. **Recovery.** Revert the resolver and require new reviews for incompatible pending plans. Preserve historical results.

### R11d — Date and time reconciliation

Extend `_time_window`, `_clock`, `_local_time`, API `_filters` and the existing time/location override controls. Parse English month names, ISO dates, site-local relative dates, exact seconds, noon, midnight, before/after and ranges with or without “from”. Freeze the reference instant for tests and a review. A clock-like token that fails parsing requires clarification.

**Proposed defaults.** Explicit picker and ISO clocks use 24-hour notation. Treat a dated zero-padded 12:55:00–12:55:10 range as noon, consistent with EDIT-053. For ambiguous conversational times such as “around twelve”, offer AM/PM choices and request missing bounds. Resolve a single-sided bound against the existing reviewed interval or ask for the other bound. Clarify ambiguous numeric dates, invalid local times and unclear day rollover. Keep midnight, explicit next-day ranges and daylight-saving transitions in tests.

**Exit.** On the audit fixture the ten-second example resolves to 07:25:00–07:25:10 UTC. Verify the start is included and the end excluded. A typed 24 December against a 25 December picker must offer “Use prompt” and “Use selection”. Exercise both choices and the corresponding location conflict. Re-run all nine probes. Verify the selected fields, chips, persisted scope and results agree. No unparsed clock can expand to a day. **Recovery.** Fall back to an explicitly reviewed picker interval when automatic parsing is unavailable. Retain original prompt text.

### R11e — Preserve clothing descriptions through retrieval

`_attributes` sorts colours and garments separately. `query_description` then concatenates them. Swapping the colours can therefore produce identical encoder inputs. Fix this loss before judging model quality.

- Preserve ordered garment phrases, shades, modifiers, unknowns and their source spans. Normalize bounded aliases such as jeens, tshrt and jacet. Keep legacy flat summaries readable. Represent unresolved alternatives explicitly. Bind a correction to its intended item. Ask when the association is ambiguous.
- Generate text from reviewed positive pairs, for example “a person wearing a red jacket and blue jeans”. Preserve the photo query path. Inspect `query_vectors`, `scripts/processing/archive_worker.py` and the semantic model fingerprint. Include the normalized phrase and interpretation version in any query cache key.
- Compare the old and proposed query descriptions on identical indexed candidates. Record exact text, vector similarity, rank and camera/time for both colour swaps and all 12 OBS probes. Verify different text vectors and demonstrate a changed ranking on a discriminating fixture. If the SCOUT rankings are identical, keep that acceptance result open and diagnose separately. Never manufacture rank differences.
- This changes the text query only. Keep stored semantic and appearance vectors, dimensions, preprocessing and distance metrics compatible. If the gallery encoder must change, stop and document a separate versioned migration, capacity budget, parallel index and rollback decision before reindexing.

**Exit.** All known pairings survive review, follow-ups and encoding. Compare top-1/5/10 outcomes with baseline under the same scope and report regressions case by case. **Recovery.** Restore the previous query formatter and invalidate only affected query caches. Keep M17 training separate.

### R11f — Explain unsupported and partial requests

Use `interpret`, `get_capabilities`, `plan_prompt`, `refine_prompt` and the Search review to classify each meaningful clause as executable, ambiguous or unsupported. Apply these proposed product rules equally to initial queries and follow-ups.

| Request | Response and execution |
|---|---|
| Missing time or conflicting camera | Ask one actionable question. Preserve the photo and other resolved fields. |
| Yellow hoodie with a black backpack | Explain which clothing can be searched and that bag presence cannot be verified. Offer **Search supported details** and **Edit search**. |
| Photo plus jacket and walking direction | Retain the photo and supported attributes. List the omitted action. Require explicit acceptance of the reduced scope. |
| Vehicle, identity by name, prediction, unsupported negation or event-only question | Explain the limitation. Disable submission and allow editing. Never turn “not red” into “red”. |
| Requested region partly indexed | Show exact searchable intervals, gaps and coverage. Require review of the available portion. Zero usable coverage cannot execute. |

**Contract.** The reduced-search action requests a fresh review with the omitted clauses visible. Bind approval to the exact site, draft version, input, photo revision and dropped constraints. Reset it after edits. Validate the decision on the server. Disallow stale or fabricated confirmations and direct submission of unsupported plans. Keep location/time restrictions intact. Require the normal submit action after review.

**Exit.** Replay SEARCH-002/152 with and without photos, and the unsupported negatives in the matrix. Confirm no jobs or result rows on refusal, no silent text-only fallback and exactly one submission on a double click. **Recovery.** Disable the reduction action and retain explanation plus edit if consent cannot be validated.

### R11g — Ordering and conversations

**Ranking.** Inspect `_quantity`, `_rank_slice`, `_rank_key`, `retrieve` and `app/search/archive_ranking.py`. The SQL can order by time before LIMIT, losing more relevant candidates. Recognize unnumbered earliest/latest and separate sort from count. Build a bounded relevance pool across segments and modalities before chronological ordering. Use the existing mixed retrieval depth as a starting point. Test a known irrelevant early frame, relevant later frame, ties, multiple segments, photo-only and mixed searches. Apply deterministic tie breaks and the final limit after filtering. Label bounded results “Earliest among matched candidates” and disclose truncation. Require evidence before advertising exhaustive earliest sightings.

**Counts.** Resolve tracklets and supported statistics aliases. Explain the unit and grouping window for “most crowded”. Clarify where no valid statistic exists. Distinguish tracklets from unique people. Implement per-camera grouping and duplicate policy only with a defined key and tests, otherwise give an explicit limitation. Verify Camera 2 counts against scoped database totals.

**Conversation.** Keep an editable conversation when no plan ID exists. Use the current draft and unresolved fields for pre-plan clarification, then the existing follow-up endpoint once a valid context exists. Preserve photo expiry and avoid persisting temporary evidence. Version requests, ignore late responses and prevent rapid double submissions. Restore the prior workspace on Back. Replace obsolete person banners when switching to statistics. Re-enable submission after a valid correction.

**Exit.** Replay all 20 conversations turn by turn, including blocked original turns. For CONV-003 verify photo Back, 004 time narrowing, 007 statistics and 001 the earliest-three refinement. Track scope, enabled actions and previous results at each turn. **Recovery.** Revert ranking and conversation changes independently. Keep explicit unsupported states for any disabled action.

### R11h — Repeat the audit and prepare acceptance

Build a repeatable test matrix from the frozen audit before changing case expectations. Keep stable SEARCH, CONV and OBS IDs, fixture version, local clock, input mode and exact expected scope. Store sanitized expectations in tests. Keep raw media, logs, tokens and generated artifacts outside Git. Reserve at least 30 unseen English paraphrases covering time, cameras, exclusions, attributes, unsupported clauses and corrections. Record expected outcomes before running them.

| Check | Required evidence and proposed gate |
|---|---|
| Scope and integrity | Zero known silent camera/time expansion, inverted exclusions, wrong-site evidence, unapproved dropped clauses or new indexing jobs caused by Search. Compare submitted scope and every returned timestamp and camera. |
| Intent and clarification | Re-run 165 standalone cases and 20 conversations via browser. Check every expected clarification and supported intent in deterministic tests. Require every listed edit regression to pass. Report remaining partial/failed cases individually. |
| Retrieval | Repeat the original 62 submissions under equivalent conditions where still valid, plus newly executable cases. A deliberately blocked former submission must prove the corrected behavior. Require no unexplained 5xx, duplicate submissions or failed eligible retrievals. |
| Visual relevance | Repeat all 12 OBS examples, reporting rank, missed targets and before/after counts by scope. Review any regression before approval. Use held-out labels for formal accuracy in M17. |
| D-01 and latency | For upload and paused frames, photo-only and combined, run three cold and three warm attempts per combination on isolated workers (24 total). Measure detection, selection, planning, submit and retrieval. Distinguish startup 503, detector timeout and pending planning beyond 60 s. Report timings, sample sizes, median, worst and p95 only for sufficiently large groups. |
| Operator UI | Seven tabs at 1440, 1366 and 390 px, short desktop and actual 200% zoom. Exercise keyboard, touch, long names, blocked storage, failed refresh, offline recovery, expiry, Back and unsaved site switches. |
| Deployment | Verify isolated upgrade, rollback, site restrictions, same model fingerprints and unchanged source checksums. Record primary deployment separately. |

These are proposed release gates. A silent scope error can invalidate an investigation, so one confirmed instance blocks release. The audit includes deliberately unsupported inputs. A truthful refusal is a pass when appropriate. Keep the original verdict, new verdict, reason and reproduction evidence side by side. Report separate counts for planned, submitted and retrieved cases. Never count skipped checks as passes.

## Execution and handoff

- **Local resources.** Use the existing Sequence 1 eight-camera preview, CPU worker, Edge/Playwright and isolated PostgreSQL/pgvector copy throughout R11. R11a–d need the registry and controlled fixtures. R11b and e–h also need real playback, indexed features and the relevant local workers. Capture host configuration, worker count, model, free disk and load before comparing timings. Keep the primary archive read-only during rehearsal.
- **Test entry points.** From the repository root run `npm --prefix web run build`, `python -m pytest tests/unit/test_prompt_planning.py` and `python -m pytest tests/unit` in the configured environments. Use disposable services for database tests including `tests/integration/test_site_classification.py` and `tests/integration/test_indexing_progress.py`. Extend the existing browser checks in `scripts/processing/r8a_browser.py` and `scripts/processing/setup_timing_browser.py`. Inspect each script's required arguments and fixture safeguards. Run targeted checks per stage and the complete suite on the candidate.
- **Evidence.** At each stage record commit, environment, exact commands, case IDs, expected versus actual outcomes and Pass/Fail/Pending. R11h reconciles every row against the operator edits. Resolve blockers, retest changed areas and issue a new candidate hash after fixes. Preserve the original audit for comparison.
- **Acceptance.** Run [R9h](V2_R9_IMPLEMENTATION_PLAN.md) and [R10k](V2_R10_IMPLEMENTATION_PLAN.md) against the same candidate. Record the independent uncoached operator trial and owner decision separately in the planned R10 local report. Include historical map revision switching, playback drift, cleanup/rebuild, recovery and rollback. Start M16 only after both local passes and all release blockers are resolved.
- **Dataset.** No external drive is needed to begin. Follow the [SCOUT data plan](../guides/V2_SCOUT_DATA_PLAN.md) and [fine-tuning plan](../guides/V2_CLIP_REID_FINETUNING.md). Keep Sequence 1 held-out identities sealed and Sequence 2 reserved for the verified 22-camera showcase and system evaluation. Keep full-site sign-off pending the real dataset checks. Preserve M17 as the final stage.
