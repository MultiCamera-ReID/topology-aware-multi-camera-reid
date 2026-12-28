# Project V2 milestone guide

**Current delivery plan.** Follow the [revised roadmap](V2_REVISED_IMPLEMENTATION_PLAN.md#delivery-around-the-january-4-archive-handover) through R9g, owner review, R9h and the M16 local candidate. Full-site verification follows the drive handover before M16 sign-off and M17. The roadmap maps EDIT-001 through EDIT-011 to R0–R7 with the indexed-only search foundation due before R4 and final acceptance in M16 and M17. The table below records the original milestones.

This index follows the delivery gates in the [V2 blueprint](V2_PROJECT_BLUEPRINT.md).
Each milestone has an owner document and a practical completion check.

| Milestone | Focus | Current state | Owner document |
|---|---|---|---|
| M0 | Audit V1 code, data, hardware, tests and research baseline | Complete | [M0 audit](M0_AUDIT.md) |
| M1 | Add archive schema, coverage, retry safety and migration rehearsal | Complete. Fresh upgrade/downgrade, restored-data replay, idempotency, leases and V1 route parity verified. Real source mappings still require operator evidence during M3 onboarding. | [M1 plan](M1_IMPLEMENTATION_PLAN.md), [M1 rehearsal](M1_REHEARSAL.md) |
| M2 | Register sites, locations, cameras, recorder channels and recordings | Complete. API, lifecycle validation, local registry UI and Nginx proxy verified against isolated integration fixtures. | [M2 registry guide](M2_REGISTRY.md) |
| M3 | Discover recordings from folders and supported sources | Complete for local folders, read-only mounted shares and operator-mapped standard video exports. Scans are paginated; preview, selected-file probe/hash, reconcile, replacement detection and idempotent catalogue registration are implemented. Vendor SDK/ONVIF adapters remain gated on client capability evidence. | [M3 discovery](M3_DISCOVERY.md), [Blueprint, installation and connectors](V2_PROJECT_BLUEPRINT.md#2-installation-and-first-investigation) |
| M4 | Configure, revise and verify camera topology | Complete for operator-defined site graphs and structural validation. Immutable snapshots, directional transitions, symmetric overlaps, effective periods, stale-edit conflicts, review warnings and the registry editor are covered. Physical route truth remains site-owner evidence; search use is a later milestone. | [M4 topology](M4_TOPOLOGY.md), [Blueprint, topology-aware association](V2_PROJECT_BLUEPRINT.md#6-topology-aware-association) |
| M5 | Schedule on-demand segments, share work and resume attempts | Complete for explicit camera/time scopes: bounded plans, local-file checks, cache reuse, per-request subscribers, dependency-aware claims, pause/resume/cancel, attempt fencing and retry APIs. Stage processors, prompt planning and playback UI are later milestones. | [M5 on-demand scheduling](M5_ON_DEMAND.md), [Blueprint, indexing and recovery](V2_PROJECT_BLUEPRINT.md#5-indexing-and-recovery-contract) |
| M6 | Parse prompts into a validated search request | Complete for deterministic person, time, registered-location/topology and coverage planning, with a review UI. Search execution and result ranking remain M7. | [M6 prompt planning](M6_PROMPT_PLANNING.md), [Blueprint, prompt contract](V2_PROJECT_BLUEPRINT.md#7-prompt-contract-and-capability-roadmap) |
| M7 | Search indexed text, image, time and location scopes | Complete for the first on-demand person-search path. Verified 8 SCOUT demo cameras through tracking, CLIP vector storage, ranked request-scoped results and crop retrieval. The known 4-second-per-camera catalogue gap is returned as partial coverage. Cross-camera identity association remains M8. | [M7 archive search](M7_ARCHIVE_SEARCH.md), [Blueprint, proposed API and screens](V2_PROJECT_BLUEPRINT.md#8-proposed-api-and-screens) |
| M8 | Measure topology-aware association against appearance baseline | Complete for the first 60-second, 8-camera SCOUT scope. Both variants used 333 tracklets; topology-aware pair F1 was 0.115 vs 0.077 appearance-only (148 GT-labeled tracklets, 209 possible positive cross-camera pairs). This is a development sample, not held-out evidence. | [M8 topology association](M8_TOPOLOGY_ASSOCIATION.md), [Blueprint, topology-aware association](V2_PROJECT_BLUEPRINT.md#6-topology-aware-association), [Blueprint, evaluation](V2_PROJECT_BLUEPRINT.md#11-evaluation-and-release-evidence) |
| M9 | Add validated object, activity, event and statistics capabilities | Complete for the validated development scope: capability availability is exposed per site, tracklet counts and leaders include coverage, and unsupported object/activity/event/unique-person requests have typed, explicit limitations. Those model-backed capabilities remain disabled until labelled examples and measured validation are available. | [M9 extended prompts and statistics](M9_EXTENDED_PROMPTS.md), [Blueprint, prompt contract](V2_PROJECT_BLUEPRINT.md#7-prompt-contract-and-capability-roadmap) |
| M10 | Add English conversational refinement | Complete: tested plan-scoped follow-ups, saved turn history, clarification recovery and reviewed replacement plans. English only. | [M10 conversational prompts](M10_CONVERSATIONAL_PROMPTS.md), [Blueprint, prompt contract](V2_PROJECT_BLUEPRINT.md#7-prompt-contract-and-capability-roadmap) |
| M11 | Measure CPU/GPU profiles, latency, memory and index scale | Complete for the CPU installation. Includes device selection, review estimates, configurable ReID, a two-minute independent clip and ranking through 74,800 replicated candidates. CUDA timing is deferred until hardware is available. | [M11 measurements](M11_PERFORMANCE.md) |
| M12 | Add optional continuous indexing | Complete for registered local archives. Fresh indexing, foreground priority, pause, restart, resume, late arrival and cache reuse verified. | [M12 indexing](M12_INDEXING.md) |
| M13 | Add cache limits, expiry, cleanup and capacity forecasts | Complete for the local archive cache: per-site limits, five-minute cleanup, vector-first budget eviction, evidence retention, abandoned-crop cleanup and observed-growth forecasts are implemented. Verified on the M5 preview and an isolated migration cycle. | [M13 cache lifecycle](M13_CACHE_LIFECYCLE.md), [Blueprint, storage and operations](V2_PROJECT_BLUEPRINT.md#9-storage-retrieval-and-operations) |
| M14 | Simulate recording sources and faults | Complete for local-folder catalogue behavior: 32 mapped folders, paged growth, exact duplicates, replacement, missing files, source disconnect/reconnect and corrupt exports were exercised in an isolated sandbox using the local SCOUT frames. This is not a 32-camera processing benchmark. | [M14 source simulator](M14_SOURCE_SIMULATOR.md), [Blueprint, migration and delivery gates](V2_PROJECT_BLUEPRINT.md#10-migration-and-delivery-gates) |
| M15 | Complete archive search, coverage, playback and administration UI | Implemented for local archives. Chrome displayed the eight SCOUT previews and played a saved search result. Full operator acceptance remains open. | [M15 archive workspace](M15_ARCHIVE_UI.md) |
| M16 | Package installation, permissions, offline operation and recovery | Not started | [Blueprint, installation](V2_PROJECT_BLUEPRINT.md#2-installation-and-first-investigation) |
| M17 | CLIP-ReID fine-tuning and integration, followed by reproducible accuracy, reliability and resource evaluation | V1 evidence recorded. V2 fine-tuning and final evaluation are pending. | [Revised M17 plan](V2_REVISED_IMPLEMENTATION_PLAN.md#m17--fine-tuning-controlled-evaluation-and-release-decision) |

## Recommended implementation order

Complete and commit each milestone's acceptance evidence before depending on it
from the next milestone. M3 can validate catalogue behaviour against manually
registered M2 recordings. M4 stores topology revisions for registered cameras.
M5 consumes the M3 catalogue and M4 scope. M6 and M7 then plan and execute a
user's request against M5 coverage.

## Current entry points

- Read [the blueprint](V2_PROJECT_BLUEPRINT.md) for system decisions and data contracts.
- Read [M0](M0_AUDIT.md) for measured V1 limitations and local evidence.
- Read [M1](M1_IMPLEMENTATION_PLAN.md) and [its rehearsal](M1_REHEARSAL.md) for schema and migration constraints.
- Read [M2](M2_REGISTRY.md) for registry use and testing against a disposable database.
- Read [M3](M3_DISCOVERY.md) for mounted-root setup and local-folder discovery.
- Read [M4](M4_TOPOLOGY.md) for site graph setup, validation and revision behaviour.
- Read [M5](M5_ON_DEMAND.md) for no-upload planning, subscriptions and worker attempts.
- Read [M6](M6_PROMPT_PLANNING.md) for supported prompt forms and the review boundary before search execution.
- Read [M7](M7_ARCHIVE_SEARCH.md) for the local archive worker, semantic search and evidence flow.
- Read [M8](M8_TOPOLOGY_ASSOCIATION.md) for the appearance baseline, topology comparison and identity evaluation.
- Read [M13](M13_CACHE_LIFECYCLE.md) for cache budgets, evidence retention,
  automatic cleanup and capacity forecasting.
- Read [M14](M14_SOURCE_SIMULATOR.md) for the disposable 32-folder source
  simulator and its fault scenarios.
