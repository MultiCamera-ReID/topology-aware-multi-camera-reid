# PersonReId final product features and delivery plan

Use the [master roadmap](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md) for the current stage and next task. Its [feature status table](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#all-20-product-features) shows what exists and what remains for each feature.

**Planning baseline** — 29 December 2026, projectV2 through the local R11g working tree. The status column describes that historical baseline. The other columns describe proposed work and tests.

## Decision on fine-tuning

**Build the measurement tools first. Run M17a after R14a, before finalizing automatic grouping and journey decisions. Keep M17b at the end.** Continue R11h and M16 now. No training run is needed to finish those stages.

A good pretrained encoder can support every proposed workflow in principle. The practical question is whether the selected encoder can distinguish the same person from similar-looking people across this site's cameras at an acceptable error rate. The model can change that answer. It can also change the meaning of a similarity score. For that reason, separate the software implementation from acceptance of its automatic decisions.

| Decision | When to implement | When to trust the result |
|---|---|---|
| Parse a request, resolve the Library, list nearby cameras, navigate or manage indexing | R12–R13 | Test against the registry, permissions and real action outcomes. No Re-ID dependency. |
| Rank clothing descriptions and show matching cameras | R13–R14a | Evaluate the semantic encoder separately. Appearance fine-tuning alone cannot fix a weak text-to-image match. |
| Sort photo matches, lock a person, collect feedback, display a timeline or draw the map | Existing foundation, extend in R14a onward | Test mechanics with the base model. Repeat accuracy and ranking checks with the selected version. |
| Decide whether sightings belong together, combine reference photos or automatically suggest the strongest person | Prototype in R14a | Finalize cutoffs, weighting and rejection rules in R14b on development data for the selected model. |
| Automatically propose a route, infer a transition or suggest a camera connection from repeated matches | Build graph logic and fixtures early | Recompute associations in R15. Validate wrong-person links, missing visits and route errors before enabling automatic suggestions. |
| Publish confidence percentages or accuracy claims | Instrument now | Only after calibration and independent evaluation. Otherwise show relative match strength and uncertainty. |

**If fine-tuning does not help**, retain the frozen base model. If neither version meets the required false-match budget, keep manual lock and reviewed journeys, disable automatic selection and record the failed gate. An operator can still investigate. A checkpoint is never promoted merely because training finished.

## Final sequence after M16

This refines the [main roadmap](../architecture/archive_platform_implementation_plan.md) by placing the existing M17a and M17b tasks at different points. R14a and R14b are parts of R14. The numbering preserves existing references. R12–R19 are proposed work, not completed milestones.

| Order | Stage and prerequisites | Deliverable and exit test |
|---|---|---|
| 0 | M16 handoff after R11h | Demonstrate offline install, permissions, worker startup, upgrade, backup, restore and rollback. Complete the existing full-site checks before training. Preserve model paths, setting versions and per-site data on upgrade. |
| 1 | R12 — Language interpretation, after M16 | Freeze a parser benchmark and typed action contract. Compare parser-only and optional local LLM fallback. Ship the fallback only if it passes the tests below. R13 must work with the parser alone. |
| 2 | R13 — Universal search and investigation commands, after R12 | Route queries to real application services, return camera lists, resolve follow-ups and expose permission-checked actions. Pass the end-to-end example below with the LLM disabled and repeat with it enabled if selected. |
| 3 | R14a — Baseline retrieval and experiments, after M16 | Freeze the current encoder, evaluation harness and labelled development cases. Implement versioned scoring, candidate groups, feedback and multi-photo prototypes behind switches. Measure base errors, latency and disk requirements. R14a can run alongside R12–R13. |
| 4 | M17a — Train and select the appearance encoder, after M16 sign-off and R14a | Verify the fixed partitions, train from pretrained weights, compare on validation, import and reload the candidate, test a separate appearance index and rehearse rollback. Record a base or tuned candidate. No held-out scoring yet. |
| 5 | R14b — Validate matching, after M17a | Calibrate the chosen model's reference selection, grouping, feedback and combined retrieval on development cases. Freeze operating points or leave uncertain features in review-only mode. |
| 6 | R15 — Topology and proposed journeys, after R14b and R13 | Apply the published map when enabled, compare with appearance alone, explain conflicts and support review of competing routes. Test with wrong clocks, blind spots, overlapping views and no map. |
| 7 | R16 — Investigation playback and maps, after R15 | Link timeline, graph, floor plan and original footage. Play a reviewed journey across cameras and verify time alignment. UI prototyping can start with fixture journeys earlier. |
| 8 | R17 — Cases, evidence and reports, after R16 | Save, resume and export reviewed investigations. Verify access boundaries, expired evidence and report reproducibility. |
| 9 | R18 — Operations and archive integrations, after M16 | Test storage limits, throughput, monitoring, recovery and the supported source adapters under concurrent search and indexing. Begin capacity work early. Vendor-specific connectors have independent release gates. |
| 10 | R19 — Product usability and integration, after R12–R18 | Test the complete package with new operators, keyboard navigation, desktop, narrow screens, 200% zoom and both colour themes. Resolve blockers and freeze the release candidate. |
| 11 | M17b — Independent evaluation, after R19 | Run the frozen comparison on sealed data, document regressions and decide which capabilities qualify for release. No checkpoint, threshold or prompt changes using the final test cases. |
| 12 | Final release, after M17b | Complete the final feature, UI and performance review and freeze the candidate. Only then build the Windows, macOS and Linux installers with approved versions. On each supported target repeat clean install, upgrade, offline startup, data restore and rollback. Publish measured limits, supported hardware, operating instructions and known gaps. |

If the full archive is delayed, follow the [drive handover plan](../architecture/archive_platform_implementation_plan.md#when-the-drive-is-available). Continue local parser, interface, fixture and evaluation-tool work. Keep full-site and final accuracy sign-off open.

## Feature catalogue

**Essential** means required for the core investigation release. **High** means planned for the complete product, independently deferrable if a documented fallback works. **Extension** means a separately qualified integration. A failed safety or permission check blocks the affected feature at every priority. Existing means present in the repository, with production acceptance still subject to M16 and final testing.

### Search and control

| ID and priority | Current implementation | Desired behaviour and example | Stage and dependencies | Acceptance test |
|---|---|---|---|---|
| FP-001 · Essential interpretation, optional LLM | English rules, clarification, time and camera resolution, explicit omitted terms. No general LLM router. | Understand informal phrasing such as “the guy in navy after lunch”. Preserve navy and ask for the missing day and time. | R12, M16 local runtime and permissions | Pass the frozen comparison below. With missing weights or an inference timeout, retain the draft, fall back safely and execute no guessed command. |
| FP-002 · Essential | Search ranks observations. Operators can lock a reference and review journey candidates. No validated automatic identity cutoff. | Show the strongest candidates first, suggest one reference when evidence is strong, then plot a provisional route from that reference. | R14a, M17a, R14b, R15. Requires FP-005, 009, 011 and 020. | A strong reference produces a proposal. A tie, poor crop or absent person produces alternatives or no selection. Suggested visits never become confirmed without review. |
| FP-003 · Essential | Separate Cameras, Search, Setup, Coverage and Storage screens. Search already handles several intents. | One prompt can “list cameras near the library”, “open Camera 5”, “show cameras with blue jeans sightings” or “begin indexing Camera 3”. | R12–R13, action registry and M16 authorization | Camera lists match the active graph and permissions. Visual results include only cameras with evidence. A repeated command starts one operation. A denied command changes nothing. |
| FP-004 · Essential | R11g has follow-ups, draft correction, prior reviews, temporary photos and scope inheritance. | “Only the library”, “lock the second one”, “where next?”, “undo”, branch and resume an investigation. | R13 and R17, stable result IDs and FP-012 | Reordering invalidates stale ordinal references. Back restores the correct scope. Switching site, case or operator cannot reuse another person's photo or lock. |
| FP-005 · Essential | One observation per local track and existing appearance/topology association. A person can have several tracks. | Group likely sightings into reviewable person cards with best crop, other angles, cameras, time range and split/merge. | R14a–b, M17a and versioned track IDs | Repeated tracks group in labelled examples. Similar outfits remain separable. Split and merge are reversible. Report false merges and false splits against the ungrouped baseline. |
| FP-006 · Essential | Journey review supports accepting and rejecting sightings. Search-wide feedback reranking is pending. | “This is the person”, “exclude this candidate”, “uncertain” and undo. Use confirmed examples within this investigation. | R14a–b, FP-005 and model versions | A rejected example stays excluded in the active review. Undo restores the original ordering. Uncertain examples cannot silently train or update the reference. |
| FP-007 · High | One temporary selected photo or paused-frame crop, with combined text search. | Combine front, side and rear views. Warn if references disagree or have poor quality. | R14a–b, temporary photo storage, FP-006 | Compare one versus several references on identical candidates. A conflicting photo requires review. Removing or expiring references clears their contribution. |

### Investigation and evidence

| ID and priority | Current implementation | Desired behaviour and example | Stage and dependencies | Acceptance test |
|---|---|---|---|---|
| FP-008 · High | Playback, locked journeys, visit review and clip access exist. | A synchronized multi-camera timeline with next/previous visit, speed, before/after context, simultaneous views and “Play entire journey”. | R16, FP-002, clock mapping and playback | Selecting a visit opens its camera at the recorded time within the agreed playback tolerance. Gaps are visible. Continuous playback never invents footage. |
| FP-009 · Essential | Directed graph editor, revisions, search opt-in, suggestions and soft topology scoring exist. | Use travel times, overlapping views, floors, entrances, blind spots and alternate routes. Explain why an implausible five-second transition was downgraded. | R15, FP-002, clocks and published map | Switching the map off reproduces the appearance baseline. A bad edge cannot erase visual evidence. A new map requires a new review. Report topology gains and losses separately. |
| FP-010 · High | Graph layout and journey map exist. Floor-plan registration is pending. | Upload a floor plan, place cameras, draw approximate directions and coverage, switch floors and overlay visits. | R16, FP-009, site-scoped file storage | Save and reload positions across screen sizes. A multi-floor route retains visit order. Missing floor plans fall back to the graph. Export respects access rules. |
| FP-011 · High | Result scores, evidence and some topology reasons are available. | Explain “Why this match?” using appearance, time, connected cameras, quality, competing results and missing coverage. | R14b–R15, scoring provenance | Each displayed reason traces to a stored input or computation. An unavailable signal is labelled. Raw cosine or fusion scores never appear as identity percentages. |
| FP-012 · High | History, saved reviews and journey revisions exist. Full cases are pending. | Create a case, attach searches and persons, bookmark footage, add notes, branch, close and reopen. | R17, M16 roles and retention, FP-004 | Resume a case after restart with its original model/map references. Unauthorized accounts cannot retrieve it. Expired media is clearly marked. |
| FP-013 · High | Saved journey preview, print and export flow exists. | Generate a report with scope, timestamps, camera names, evidence, gaps, operator notes and versions. Offer PDF, map PNG, CSV, JSON, selected clips and a journey video where permitted. | R17, FP-008, 010, 012 and 017 | Exports match the selected saved revision. Suggested and inferred steps remain distinct. Denied or expired media cannot be exported. Check timestamps after video concatenation. |
| FP-014 · High | Clarification, partial coverage, explicit exclusions and retry controls exist. | Explain weak results and offer a better photo, nearby cameras, a wider interval or fewer filters. | R13, R14b and R18 | Distinguish no recording, no index, worker failure and low similarity. Preview every scope expansion and require confirmation before running it. |

### Operations, models and deployment

| ID and priority | Current implementation | Desired behaviour and example | Stage and dependencies | Acceptance test |
|---|---|---|---|---|
| FP-015 · Essential | Background indexing, stage progress, camera controls, coverage, cache and retention exist. | Explain stalled work, estimate time and storage, prioritize cameras, monitor CPU/GPU, detect missing or corrupt footage and clock drift. | M16 and R18, worker telemetry | Disconnect a source, stop a worker and simulate low disk. Show the correct cause, preserve originals, resume without duplicate work and report measured recovery time. |
| FP-016 · Essential | Encoder registry, fingerprints and offline importer exist. Final tuned model qualification is pending. | Import, compare, activate and roll back an encoder without losing evidence. | R14a, M17a, R14b and M17b | Verify checksums, load the model on the target machine, reject incompatible vectors, regenerate dependent data and restore the base model with its index. |
| FP-017 · Essential | Site checks, temporary photo expiry and selected confirmations exist. Deployment-wide role enforcement needs M16 acceptance. | Local authentication, camera and action permissions, audit history, export restrictions, retention, backup and recovery. | M16, every subsequent stage | Direct API calls and assistant commands enforce the same restrictions. Sign-out clears temporary state. Restore a backup and verify access permissions and saved decisions. |
| FP-018 · High | Tabbed workspace, responsive controls, sidebar, playback and review screens exist. | Add an overview, unified assistant, cases, health, light/dark modes, shortcuts, onboarding, full screen and recent work. | R19, with usability checks during each stage | A new operator can connect footage, explain coverage, find a person, review the route and export unaided. Verify keyboard focus, zoom, contrast, Back and unsaved work. |
| FP-019 · Extension | Folder discovery, recording registration, playback and indexed retrieval exist. Vendor support varies. | Support external drives and authorized NAS paths first, then qualify RTSP, ONVIF and vendor adapters separately. | R18 onward, documented vendor access and test environment | For each adapter verify camera identity, timestamps, reconnect, duplicate handling and read-only operation. A monitoring web login alone is insufficient evidence of archive access. |
| FP-020 · Essential | Local benchmarks and audit probes exist. Full independent accuracy and capacity results remain pending. | Compare model, topology, language and operational performance under documented conditions. | R14a, R18, R19 and M17b | Publish reproducible denominators, thresholds, errors, per-camera results, resource use and a release decision for each feature. Preserve failed cases. |

## R12–R13 design for the universal assistant

1. **Parse locally first.** Extract intent, subject, clothing pairs, camera/location IDs, site-local time, requested output, order, limit and unresolved terms. Preserve source words and conversation revision. Check for unsupported clauses even when part of a prompt parsed successfully.
2. **Use a local model selectively.** Benchmark small quantized instruction models, initially 1–4B parameters if the target machine can run them. Invoke one only for unresolved language or ambiguous references. Pass the prompt, relevant prior fields, allowed actions and authorized labels. Keep raw footage, vectors, credentials and photos out of the language model.
3. **Return a typed proposal.** Allow only registered intents such as list nearby cameras, navigate, review indexed search, group results by camera, lock a candidate, review journey, inspect health or change indexing. Each handler declares its arguments, permissions, expected effects, confirmation rules and failure response. Reject unknown fields, invented IDs and arbitrary SQL, shell commands or filesystem operations.
4. **Validate on the server.** Resolve names against the current site. Ask which library if there are two. Check time zone, map revision, selected photo, result revision, available index and permissions. An ambiguous time or destination remains unresolved until the operator answers. R11f consent still applies to omitted constraints.
5. **Execute and show the outcome.** Read-only navigation and authorized lookups can run immediately. Review searches before submission. Preview the scope and resource impact of changes. Bind confirmation to the exact action, user, site, arguments and revision. Recheck permission, execute once and show the job ID or actual failure. Never expose deletion of original recordings as an assistant command.
6. **Recover gracefully.** If inference fails, times out or competes with indexing, offer the normal form and preserve validated fields. Allow the operator to disable the model. Keep inference local and test with network access unavailable.

**Proposed evaluation protocol.** Prepare at least 200 labelled English requests, including unfamiliar wording, corrections, ambiguous dates, invalid camera names, negative clauses and denied actions. Keep an unseen portion locked during development. Score complete intent and field correctness, appropriate clarifications, silent scope expansion, unsupported execution, median and p95 response time, peak memory and indexing throughput. Compare the same prompts on the same hardware. Require zero unauthorized or unconfirmed changes in the test suite, no loss on established critical cases and a measured improvement on unseen phrasing within the agreed hardware budget. If it fails, release the parser with guided clarification and retain the LLM as an experiment.

### One investigation from the operator's perspective

| Operator says | Expected response |
|---|---|
| “List all cameras near the library.” | Resolve the Library location. Return cameras there and, separately, their permitted one-hop neighbours on the active map. Label direction and connection. If the map is unavailable or disabled, show direct assignments and explain the limitation. |
| “Which of those saw someone in blue jeans today between 12 am and 12;30 am?” | Propose 00:00–00:30 in site time and show the punctuation correction. Retain the camera set. After review, group possible visual matches by camera with first and last observation, best crop, local track count and missing intervals. |
| “Show the strongest matches from the entrance.” | Resolve the entrance within that set, ask if ambiguous and rank by relevance. Explain repeated tracks. |
| “Lock the second person.” | Resolve the second card against the displayed result revision. Show the crop and camera. If the list changed, require a fresh choice. |
| “Where did they go next?” | Build a proposed route from the locked reference. Ask before widening the time or camera scope. Open any proposed visit for playback and correction. |
| “Save this case and print the journey.” | Show the reviewed visits and gaps. Check export rights. Save a revision and generate the report from it. |
| “Begin background indexing for all library cameras.” | Preview the exact camera list, current state and estimated impact. After authorized confirmation, start only eligible work once and link to progress. |

## R14–R15 design for candidate selection and journeys

**Separate the two decisions.** Matching a clothing description answers which observations look relevant. Matching a locked reference answers whether another observation might show the same person. A red jacket can be common. Never join every person above a clothing threshold into one route.

1. Rank by relevance by default. Keep chronological ordering as an explicit option with the existing bounded-results disclosure. Use semantic similarity for text, appearance similarity for photos and validated fusion for combined searches. Keep detection confidence and image quality separate.
2. Group repeated evidence using one representative observation per local track, then propose cross-camera groups only with validated appearance and time evidence. Retain the original crops and competing candidates. Allow split, merge and rejection.
3. Suggest the highest-ranked reference only if its mode-specific score clears a validated threshold, the gap from the next distinct candidate is sufficient and the crop is usable. Otherwise present alternatives. A text-only result always needs operator confirmation before it becomes the identity reference. A selected reference photo can seed a preview directly.
4. Retrieve candidates within the approved cameras and time range using that reference. Compare against multiple confirmed views if available. Never feed an unreviewed suggestion back as the sole reference for the next hop. This limits drift to another person.
5. Construct a time-ordered graph of possible visits. Use camera direction, transition ranges, overlapping views, clock quality and appearance evidence. Rank coherent paths and retain alternatives. A plausible edge alone cannot establish a sighting. When the map is off, use appearance and time and show that physical connectivity was not assessed.
6. Automatically draw **proposed** visits above the approved operating point. Show borderline candidates separately. Label confirmed sightings, possible sightings, rejected matches, inferred links and recording gaps distinctly. An unobserved corridor may be a plausible connection but cannot become a confirmed visit. Require review before a confirmed report.
7. Freeze separate policies for candidate selection, grouping and journey links. Record model, preprocessing, score version, map revision, coverage snapshot and decision evidence. Revalidate after any material change. Display a probability only if reliability testing supports it for that task and operating population.

**Example.** Two similar jackets appear at the entrance and car park 15 seconds apart. The map suggests five minutes of travel. Lower the car-park transition score, show the timing conflict and preserve both clips. If the clocks are unreliable, flag the timing evidence. If two paths remain equally plausible, ask the operator to review the alternatives.

## M17 data, calibration and release gates

Use the [fine-tuning guide](scout_clipreid_training_plan.md) and [SCOUT data plan](scout_dataset_split.md) as the authoritative partition manifests. Counts below come from the existing audit and must be reverified at handover. Preserve original JPEGs and annotations.

| Partition | Permitted use |
|---|---|
| Sequence 1, cameras 0–7, frames 0–7799, 301 IDs and 17,851 training crops | M17a training from pretrained CLIP ViT-B/16. Use the filtered crop package and verify hashes and cross-camera identity separation. |
| Sequence 1 validation, frames 7800–9599, 42 IDs and 561 crops | Select the candidate using validation mAP, Rank-1, false matches and per-camera errors. Develop cutoffs here and on separate reviewed development cases. If too few independent examples exist, defer probability claims. |
| Sequence 1 held-out, 48 IDs, 232 queries and 464 gallery crops | M17b only. Compare frozen base and tuned configurations on identical query/gallery lists. Preserve all other reserved IDs under the existing data plan. |
| Sequence 2 timed archive, cameras 0, 2 and 5–24, frames 0–11959 | Verify the 22-camera roster, frame timing and footage integrity. Run capacity and recovery checks without using held-out accuracy outcomes for development. |
| Sequence 2 frames 0–10499 and 10500–11959 | Reserve reviewed cases from the first interval for independent system evaluation. Use the second interval for rehearsals. Equal numeric IDs across sequences do not establish identity correspondence. |

**Index migration.** Register the selected checkpoint through the [encoder handoff](clipreid_checkpoint_handoff.md). Measure disk headroom before building a second appearance index. Reuse compatible tracking and semantic data. Recompute dependent associations and automatic map suggestions. Never compare embeddings across incompatible fingerprints. Test a small camera subset first, retain the base index and verify rollback before a site-wide switch.

**Pre-register the release criteria.** Before opening held-out cases, record numerical targets for false links per investigation, minimum journey precision and recall, response latency, indexing throughput, storage per camera-hour and playback drift on named hardware. Choose these from operator needs and R14a/R18 measurements. No validated production confidence cutoff exists yet. The [R11e comparison](../../archive/project-history/reports/clothing_retrieval_check.md) and [R11g checks](../../archive/project-history/reports/search_ordering_and_conversation_checks.md) are development evidence. A changed ranking or a correct timestamp alone does not prove identity.

- Compare base and tuned appearance retrieval using Rank-1/5/10, mAP, false matches, missed matches, absent-person queries and camera-pair breakdowns. Report uncertainty and sample sizes.
- Compare appearance alone and appearance plus topology with the same model, candidate footage, clock mapping and manually published graph. Report wrong-person links, false merges, missed visits, route order and operator corrections. Evaluate text-only and combined searches separately.
- Measure cold and warm response times, time to first result, search while indexing, CPU/GPU memory, queue growth and backup/restore duration. Test both parser-only and optional LLM configurations. Use the [capacity decision](../decisions/solution.md) for sizing assumptions.
- Record the chosen build and failed cases. If an acceptance gate fails, disable the affected automation or retain the prior qualified version. Changes after viewing final results require new independent evidence before making a fresh accuracy claim.

**Release boundary.** The core package must allow an authorized operator to connect an archive, inspect coverage, find and lock a candidate, review a proposed journey and export reviewed evidence offline. Optional LLMs, vendor connectors and unvalidated automation remain independently switchable. Document exactly which features shipped and which require additional hardware or validation.
