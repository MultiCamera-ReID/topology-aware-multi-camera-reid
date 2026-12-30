# M1 | Persistent archive schema and migration rehearsal

**Status: complete.** The schema, coverage and lease primitives, review ledger,
dry-run importer, idempotent transfer path, restored-data rehearsal and V1 API
parity checks are implemented. Detailed measured evidence is in
[development_environment_rehearsal.md](development_environment_rehearsal.md). Production data is intentionally not promoted:
operators must confirm per-building camera, clock and media provenance during
M3 onboarding. This is a source evidence requirement, not an unfinished M1 task.

[M0 evidence](initial_repository_audit.md) · [V2 requirements](../../../docs/architecture/archive_platform_blueprint.md)

**Exit condition:** a disposable copy of V1 upgrades safely, imports the same records twice with identical results, and represents 32 cameras, missing intervals and independently reusable feature stages. Keep the default UI and processing routes on V1. M2 owns camera administration, M3 discovery, M4 graph editing and M5 actual scheduling.

## 1. Prepare an isolated baseline

- Record Git SHA, database name, PostgreSQL/extension versions, Alembic heads, disk space and V1 counts by run. Verify the next migration descends from the actual head, currently `0005_maps`.
- Take a consistent custom-format dump to protected storage. Include managed media references and a checksum inventory separately. Restore into a distinct disposable database with pgvector available. Disable workers there and mount any source footage read-only. Verify database identity before any write test.
- Compare restored counts and evaluation payloads with [M0](initial_repository_audit.md). Capture V1 run listing, replay evaluation, topology and known playback references as regression fixtures. Stop if restore fails or disk cannot hold the dump, clone, indexes and temporary work.

## 2. Add schema in dependency order

Use existing SQLAlchemy Core and Alembic conventions in a separate archive module. Prefix new tables with `archive_`. Keep V1 keys and constraints intact. Use UUIDs for persistent entities, UTC timestamptz for absolute time and integer microseconds for source offsets. Validate nonempty half-open ranges. Explicitly scope cross-table references by site.

| Order | Proposed tables | Invariants and first indexes |
|---|---|---|
| A | sites, locations, cameras | Stable IDs, site timezone, parent location in same site. Names editable. No eight-channel ceiling. |
| B | sources, channel_bindings | Store adapter type, external channel key, secret reference and effective interval. Prevent overlapping conflicting assignments for one source channel. Allow a physical camera to change recorders. |
| C | recordings, recording_revisions | Unique source plus external recording key. Immutable revision includes content fingerprint, raw time, time base, corrected UTC interval, clock revision and availability. Index camera and start time. A missing clock blocks absolute coverage. |
| D | segments, segment_inputs | Five-minute UTC buckets clipped to confirmed availability. Retain exact covered subranges and input offsets. Split or reconcile overlapping files before advertising coverage. Unique revision, bounds and segmentation version for each fragment. |
| E | model_versions, feature_work, attempts | Fingerprint weights, preprocessing, metric and dimensions. Unique work key from fragment, stage, dependency fingerprints and effective config. Attempt number fences stale writers. Index active work by state and lease expiry. |
| F | tracks, observations, media, appearance_vectors, semantic_vectors | Independent camera-local keys with source and time provenance. Deduplicate observations by track and source frame. Appearance vector(1280) per compatible track/model, semantic vector(512) per compatible crop/model. Store managed media references and expiry. |
| G | import_batches, legacy_links | Unique legacy origin, run, entity type, local key and mapping version. Record disposition, destination, input digest and reason. Preserve skipped rows for reconciliation. |

Use foreign keys and unique constraints for ownership and duplicate prevention. Validate mapping conflicts in the same transaction as insertion with a per-channel lock or database exclusion constraint. Keep normalised lookup columns for camera, time and model. Use JSON only for adapter-specific payloads and immutable evidence. Start with exact search and B-tree indexes. Defer ANN indexes, time partitions, graph snapshots and investigation tables to measured workloads and their owning milestones.

## 3. Define the coverage contract

- Separate source availability from stage state. A disconnected share is unavailable until reconciled. It must never trigger deletion. A failed decode cannot produce indexed-empty.
- Track pending, leased, partial, complete, failed and evicted per feature. Require a validated output count for completion, including zero. A missing semantic row alone proves nothing about whether analysis ran.
- A range is reusable only when compatible completed fragments cover it fully. Return actual gaps by interval subtraction. Adjacent half-open fragments share no frame. Filter display results to the exact requested scope.
- Replace a file at the same path and create a new revision. A clock correction changes time mapping and dependent results. A semantic model change affects semantic coverage. A map change only invalidates dependent associations. Preserve old provenance for review.
- Claim with a unique work key. Commit results and coverage together only for the current attempt. A retry after a crash resumes incomplete work. Reclaim unreferenced temporary files separately. Never report absent media as playable.

## 4. Import policy

Implement a dry-run-first command accepting an explicit source database identity, target database, camera mapping manifest and batch ID. Reject the live database as a rehearsal target. Emit aggregate counts, conflicts and reason codes without credentials or image content.

1. Resolve run-local camera IDs through confirmed bindings. Never infer equality across runs from channel number or display name. SCOUT relative timestamps alone cannot establish calendar dates.
2. Require source revision, absolute timing, compatible model and processing provenance before marking features reusable. Route ambiguous records to legacy-only review. Multiple runs can reference one confirmed segment. Choose a canonical compatible output and retain provenance for alternatives.
3. Import valid observations, eligible vectors and existing media references in bounded transactions. Preserve exclusion reasons. Keep exhaustive pair decisions and historic identity groups in V1, accessible through legacy references. Avoid duplicating the 753 MB decisions relation.
4. Write the mapping and checkpoint atomically. On replay, skip identical digests and report conflicting input. Never overwrite a reviewed mapping silently.
5. Reconcile by entity type. Source count must equal linked plus legacy-only plus rejected records, with duplicate links reported separately from unique targets. Check samples against original timestamps, camera, dimensions, crop and playback.

## 5. Test matrix and release gates

| Fixture or fault | Required result |
|---|---|
| Fresh empty database and restored 0005 copy | Both reach one head. V1 API fixtures, foreign keys and all five legacy run counts survive. |
| Saved eight-camera replay | Reconcile 1,939 tracks, 631 crop exclusions, 1,308 appearance vectors and 3,660 semantic vectors. Legacy-only is valid when provenance is missing. |
| Three two-camera runs | Distinct runs remain traceable. Zero semantic rows do not imply complete text coverage. |
| Zero-track video | Completed-empty requires verified source and stage evidence. Otherwise return unknown. |
| Synthetic 32-camera site plus second site | Channels above 7 work in V2. Reject cross-site references and conflicting assignments. V1 retains its existing limits. |
| Eight confirmed fixture recordings | Demonstrate successful mappings without copying media. Use synthetic UTC metadata on isolated fixtures if absolute SCOUT timing is unavailable. Label it as synthetic. |
| 10:12–10:37 query, aligned source | Six five-minute buckets, exact display bounds, zero missing after completion. A repeat inserts zero rows. |
| Mid-batch interruption, simultaneous retries, stale worker | Resume without duplicate outputs, stale completion rejected, failed transaction leaves no complete coverage. |
| Changed content, renamed camera, missing share, expired crop | Revision changes invalidate dependent work, rename preserves history, disconnection preserves data, missing previews reported. |
| Full second import | Stable destination IDs, counts, digests and coverage. Record elapsed time and incremental bytes by relation. |

## 6. Delivery and recovery

1. Commit schema and migration with fresh/upgrade tests.
2. Commit coverage queries and invalidation tests.
3. Commit importer, dry-run reconciliation and retry tests.
4. Commit rehearsal evidence containing sanitised counts, revision, restore checks, time, growth and unresolved exceptions.

Rehearse rollback on the disposable copy. Disable archive writes, route reads to V1 and verify the baseline fixtures again. Preserve new rows for investigation. Test destructive downgrade only against disposable empty V2 tables. A failed restore, unexplained count mismatch, duplicate output, false coverage or V1 regression blocks rollout. Record all exceptions before M2 begins.
