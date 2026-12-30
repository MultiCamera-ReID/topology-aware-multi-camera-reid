# Offline backup and recovery

Use the [local installation guide](local_installation.md) for the Windows CPU development package. Schedule downtime and save pending changes first. Keep the exact assembled release including recovery.py, Docker images, model assets, worker requirements and CLIP revision. A rebuilt release may have a different manifest.

## Before starting

- Back up the original recording folder separately. Keep relative paths, file contents and modification times intact. The application mounts it read-only at /archive.
- Keep snapshots on trusted, access-controlled storage with an independent copy. They contain evidence, vectors, account password hashes and reviews in unencrypted form. Checksums detect damage but cannot authenticate an untrusted backup.
- Check space for the database and managed media on the backup drive. Restoration needs the managed files plus reserve on the state drive and checks for twice the recorded database size plus reserve in Docker. Check the Docker host's actual free space too.

## Save a snapshot

Sign out, stop the worker with Ctrl+C and close other writers. Run PowerShell from the asset root. Replace the example paths, using a fresh backup name outside the installation state and original recordings.

    $worker = '.\.venv-worker\Scripts\python.exe'
    $launcher = 'artifacts/release/local.py'
    $state = 'artifacts/local-state'
    $snapshot = 'G:\PersonReIdBackups\before-upgrade-01'
    & $worker -B $launcher stop --state $state
    if ($LASTEXITCODE) { throw 'Stop failed' }
    & $worker -B $launcher backup --state $state --snapshot $snapshot
    if ($LASTEXITCODE) { throw 'Backup failed' }
    & $worker -B $launcher verify-backup --snapshot $snapshot
    if ($LASTEXITCODE) { throw 'Verification failed' }

The launcher requires stopped services. It starts only PostgreSQL, dumps the database without login sessions, copies and verifies media and videos, stops PostgreSQL and publishes the completed directory. Ignore incomplete directories. The original stays stopped until you restart it. Test a restore before relying on the backup.

## Restore a separate copy

Use a new state directory, two free ports and the original recordings root.

    $copy = 'artifacts/restore-test-01'
    $archive = 'D:\Recordings'
    & $worker -B $launcher restore --state $copy --snapshot $snapshot --archive $archive --api 8123 --web 5223
    if ($LASTEXITCODE) { throw 'Restore failed. Do not start the failed copy.' }
    & $worker -B $launcher start --state $copy

Restore checks the package and payload checksums, generates new service credentials and imports into a new PostgreSQL volume in one transaction. It compares table counts, expires interrupted leases for normal retry, checks available current recordings by metadata and SHA-256, and verifies unexpired evidence sizes. Previously unavailable files are counted separately. Reading large archives can take hours.

Open [the restored installation](http://127.0.0.1:5223/) and sign in again with the original administrator credentials. Check worker contact with status in another terminal. Compare coverage, layout, storage policy, saved journey decisions and evidence. Confirm restricted accounts cannot view other cameras. Check that completed jobs stay complete. Jobs at the retry limit may require attention.

## Failure and rollback

- Missing or changed recording. Reconnect the correct drive and verify the originals. Never substitute a different recording under the same name.
- Low space. Use another destination or free space outside the application and recording folders.
- Damaged snapshot or wrong package. Recover intact copies. Do not edit checksums.
- Interrupted restore. Retry in a new directory. A partial state and separate Docker volume can remain. The restore-incomplete.txt marker identifies the volume. Review leftovers manually before removing anything.
- Rollback. Stop the restored worker with Ctrl+C and run stop on the copy. Start the untouched original state using its original package. If it was upgraded in place, restore the pre-upgrade snapshot into fresh state with the pre-upgrade package instead. Reconcile any later changes separately.

## Independent operator acceptance

On a second supported Windows machine with assets prepared offline, a different operator must install, connect a disposable archive, index, search, save a reviewed journey and layout, and assign a restricted account. Follow this guide to back up, restore, repeat the investigation and verify permissions. Rehearse rollback. Record the release hash, hardware, elapsed times, any assistance and outcomes without credentials or photographs.

## Local rehearsal

On 2026-12-30 the schema 0033 Windows CPU candidate with manifest SHA-256
3284094CA7D1F0C5593378FF6A5CAD4766F74FCFA7FA1C363FFF67B7743F4C18
took 11.4 seconds to back up and 31.5 seconds to restore, excluding common preflight and application startup. This was a six-second single-camera SCOUT Sequence 1 fixture. These times cannot predict full archive recovery.

- The fresh installation reconciled one recording and 49 evidence files. Two saved reviews, a published layout, storage policy and access grants survived. A saved decision and evidence image were retrieved after sign-in. Old sessions were absent and restricted cache access returned HTTP 403.
- An interrupted tracking job returned on attempt two. Three completed stages stayed on attempt one.
- A missing archive and an excessive disk reserve both stopped recovery before database creation. Stopping the copy and restarting the original restored access to the same review and evidence.
- This single-host exercise leaves independent operator acceptance and full-site verification open.
