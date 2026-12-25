# M1 archive rehearsal and completion evidence

## Completion check

M1 is complete. The isolated V1 restore and fresh database each reached Alembic
head `0007_archive_features`; V1 read-only route responses and playback fixture
bytes matched before and after the restore migration. The registry, coverage,
lease-fencing and recording replay integration tests passed against
`m1_fresh7914`; the synthetic eight-channel import replay passed against
`m1_copy7914`. Those suites are deliberately split because the replay fixture
asserts the restored database identity. The test transaction rolls synthetic
rows back. No test wrote into the live V1 database.

M1 completion covers the archive schema, five-minute segment catalogue,
idempotent registration/import, partial coverage and stale-worker rejection.
It does not claim all restored V1 crops are playable or safe to index. The
legacy rows lacking confirmed per-building camera mapping, absolute clock and
verified media remain legacy-only until an operator supplies that evidence in
M3. The rehearsed DB clones and source backup are retained for repeatable work.

Baseline 7914d3d on projectV2. The host had 9.72 GiB free on D at the start.
The running scout7 database was at 0005_maps. A custom-format dump was restored
into m1_copy7914. The container and host copies have SHA-256
`221491eef694232afd2ddcba0e8e6e80d6e475e87887a4ff32acdd9d7bd7d02c`.
The host copy and SHA-256 inventory of 12 files under data/videos are in
`%LOCALAPPDATA%/SCOUT-M1-7914-backup`. The inventory covers local files only.
The copy uses vector 0.8.6 and btree_gist 1.7. Keep these databases isolated.

After upgrade to 0007_archive_features and review, both source and clone had
5 runs, 736741 decisions, 162107 observations and 1356 appearance vectors.
Ordered evaluation payload and source metadata digests matched. The fresh
m1_fresh7914 database upgraded from base, downgraded to 0005 and upgraded again.
Run tests/integration/test_archive.py with RUN_DB_INTEGRATION=1 and database
settings for a disposable m1_ database. One test passed, including the SQL
registry fixture, interval subtraction, retries, clocked segment reuse and eviction.

Use `python -m scripts.processing.archive_review` with explicit --origin scout7,
--target m1_copy7914, --site and --batch UUIDs and --manifest pointing to a
JSON file containing `{"version":"1","channels":{}}`. Create the target site
first. Configure the connection to the restore. Default mode reports counts.
Adding --apply writes the review ledger. The origin labels the restored V1 rows.
Use run UUID/channel strings as keys. A mapping alone still requires provenance review.

Dry run, write and replay reconciled 15 channels, 1990 tracks, 162107 observations,
1356 appearance and 3706 semantic records. All 169174 were unmapped. Replay
inserted zero with zero conflicts. The review relation occupied 104882176 bytes.
No feature completion was inferred. The two cloned databases persist locally.

## Final rehearsal on the isolated restore

PostgreSQL 16.15. After the retry tests the ledger occupied 113,704,960 bytes
including indexes. The largest new relation was the provenance ledger. Every
per-run count below matched the read-only source after migration.

| Run prefix | Tracks | Observations | Appearance | Semantic | Decisions |
| --- | ---: | ---: | ---: | ---: | ---: |
| 044d | 17 | 278 | 16 | 46 | 63 |
| 2fe3 | 17 | 278 | 16 | 0 | 63 |
| 55ae | 1939 | 161273 | 1308 | 3660 | 736552 |
| cb13 | 17 | 278 | 16 | 0 | 63 |
| cc9f | 0 | 0 | 0 | 0 | 0 |

FastAPI TestClient read-only sessions returned matching response hashes for
the run list, saved evaluation, topology and zero-track playback manifest.
The empty run's preview returned 404 on both. A temporary playback root with
an existing 85,434-byte MP4 served identical bytes on both. This checks the
route with a fixture. Preserve the missing-preview status for the actual run.

Run the archive registry test in both isolated databases. For the additional
replay suite set RUN_ARCHIVE_REPLAY=1 and RUN_DB_INTEGRATION=1. Select
`-k concurrent` on m1_fresh7914 and `-k synthetic` on m1_copy7914 with the
version 1 unmapped ledger above. Two simultaneous lease requests returned one
winner. The eight synthetic clocks used a four-minute UTC window and a
780,000,000 microsecond source offset. An interrupted channel rolled back,
then every channel imported once and returned zero on replay. The complete
fixture transaction was rolled back. The test compared source observation
payloads and offsets and both vector sets. It took about 18 seconds with
the coverage test. The 631 exclusions stayed linked to the original tracks.

For reviewed channels supply a new version and batch. Each channels entry
uses a run UUID slash local camera as key. Include approved=true, revision UUID,
source_zero_us, fingerprint, clock_revision, source_digest, encoder_digest,
appearance and semantic model IDs, pipeline identifier and media_verified=true.
Use the fingerprint helper on the original source and encoder JSON. Verify
the referenced files externally before attesting media availability. Each
channel transfer commits its destination links and outputs in one transaction.
Resume by repeating the same manifest. A changed manifest requires a new version.
Legacy outputs remain partial because per-frame decode evidence is incomplete.
Tracks spanning buckets belong to the first segment and retain source offsets.

The M1 rehearsal supports proceeding with M2 on disposable databases. Production
promotion requires actual channel, clock and media attestations. Keep the
rehearsal guard in place. Recovery uses V1 reads and the original dump. Avoid
downgrading populated V2 tables because downgrade removes their data.
