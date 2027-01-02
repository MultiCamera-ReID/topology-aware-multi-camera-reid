# Local installation and offline startup

This Windows CPU package runs the archive UI and API on loopback, PostgreSQL in Docker and one foreground worker. Use a trusted local account for this candidate.

## Searching during indexing

The normal launcher starts one process with separate loops for interactive queries and indexing. Keep its terminal open. Search already prepared intervals while new footage is being indexed. A first query may wait for models to load. The loops share frozen models to avoid duplicating weights. Camera evidence, coverage and permissions still limit results.

- **Pausing after the current job** means the worker can finish its current stage. Search stays available. **Resume all** restarts scheduling.
- **Stop waiting** closes the current review request. An inference already running may finish. Retry the review to reuse the submitted search.
- **Search is busy** means the service is handling other work or recently checked in. Wait briefly and retry. **No recent contact** means the API has not seen a compatible poll recently. Verify the foreground terminal and server address. A services-only start does not start a worker.
- For diagnostics, the API logs pickup time in milliseconds by action without logging query text or image data. A recent indexing heartbeat alone does not prove that interactive polling works.

## Prepare the package

Use PowerShell at the repository root on the build machine. Install Docker Desktop with Linux containers, Git, Python 3.11, Node and npm. Build the backend runtime once and install web dependencies. The assembler uses the installed image IDs and packages the current application source, migrations, configuration and compiled UI.

```powershell
docker build -f docker/backend/Dockerfile -t personreid-api-runtime .
docker pull pgvector/pgvector:pg16
docker pull nginx:1.27-alpine
npm.cmd --prefix web ci
python deployment/package_local.py artifacts/release --backend personreid-api-runtime
$images = (Get-Content artifacts/release/manifest.json -Raw | ConvertFrom-Json).images
docker image save -o artifacts/runtime-images.tar $images.API.tag $images.DB.tag $images.WEB.tag
```

Use a fresh output directory for every version. Transfer the release directory and image tar together. On the target, load the images with `docker image load -i artifacts/runtime-images.tar`. For a same-host install the assembler already created the local image tags.

## Installed assets

Run the launcher from a working directory containing these assets. Keep the release under `artifacts/release` and use a separate private state directory. The working directory can be separate from the source checkout.

- Python 3.11 Windows CPU worker environment with all distributions pinned in the packaged `requirements-worker.lock`. Prepare the environment before going offline. For a local wheelhouse use `python -m pip install --no-index --find-links wheelhouse -r artifacts/release/requirements-worker.lock` in the target worker environment.
- `models/yolov8n.pt`, `models/ViT-B-16.pt`, and the matching `configs/pipeline.yaml` from the package.
- Git checkout at `artifacts/clip_reference` with revision `eb1898b72c882875f478bebfc6d41644eece0a5d` including the tokenizer vocabulary.
- A readable recordings folder shared with Docker Desktop. Setup displays the configured host folder. Docker mounts it read-only at /archive. Keep state outside the recordings tree. Reserve at least 1 GiB on the evidence drive and check Docker Desktop disk usage separately.

## First run

Replace the example folder with the actual top-level recording folder. The default ports are 8093 and 5193. Supply `--api` and `--web` at initialization to select alternatives.

```powershell
$worker = '.\.venv-worker\Scripts\python.exe'
$launcher = 'artifacts/release/local.py'
$state = 'artifacts/local-state'
& $worker -B $launcher init --state $state --archive 'D:\Recordings'
```

In a second PowerShell window, set the same three variables and run the following privately.

```powershell
& $worker -B $launcher setup-code --state $state
```

Open [PersonReId](http://127.0.0.1:5193/) using the configured web port and the exact 127.0.0.1 address. Enter the installation code, a username and a password of at least 12 characters. The code only works before the first account exists. It cannot reset a password. Keep the password safe. The local package supports one administrator and operators with individual camera assignments. Sessions last up to eight hours. Use Sign out in the header when finished.

Create a site, choose its time zone and choose **Scan folder** in Setup and review the cameras before connecting. Keep the worker terminal open. The launcher checks image identities, locked packages, model files, source revision, disk reserve, mount access and service readiness. The first readiness check runs before the worker starts. In a second terminal use the same variables and run `& $worker -B $launcher status --state $state`. Allow the worker to start, then look for one worker seen within the last two minutes. This indicates contact, not indexing completion.

Keep `installation.json` private. It contains the installation identity, port settings, source location, reserve and generated database password. Media and videos reside alongside it. The database lives in a separate external Docker volume. Preserve all three when backing up.

### First search after startup

The local CPU launcher loads the text encoder and runs a short text example during startup. The worker logs `Text search ready after … seconds` when this completes. Web health alone only confirms that the pages and API are reachable.

When the worker reports startup, keep the review open. PersonReId checks the same request again every 2.5 seconds for up to three minutes. **Stop waiting** cancels the browser wait. **Retry review** opens the same request again. No additional search submission is needed. A missing worker, expired photo or unrelated server error requires separate attention. A failed warmup is logged and the next request can still attempt to load the encoder.

## Restart or upgrade

Press Ctrl+C in the worker terminal. For a normal restart, run the commands below. For an upgrade, first stop the old installation and [save, verify and test a snapshot](local_recovery.md) using its own launcher. Keep the original package for rollback. Then load the new images, point $launcher at the new release and run check and start with the same state path and compatible PostgreSQL major version.

```powershell
& $worker -B $launcher stop --state $state
& $worker -B $launcher check --state $state
& $worker -B $launcher start --state $state
```

Startup uses installed images with pulls and builds disabled. The API applies Alembic migrations before accepting traffic. A missing database volume stops startup. Recover the original volume and settings before retrying. For diagnostics, `--services-only` starts the containers without the native worker. Run `start` again without that flag to enable processing.

## Local verification on 30 December 2026

The installed runtime images had ID prefixes `a8ffece31e46` (API), `ccc6e83d6e35` (database) and `65645c7bb6a0` (web). A fresh isolated installation reached schema 0030. The disposable database was moved back to 0029 after saving a site. Startup from a second package upgraded it to 0030. The site ID, name, Asia/Kolkata time zone and cache policy checksum matched. The recording mount was readable, the API and UI returned HTTP 200, and the worker claimed work successfully through the polling endpoint. The final package passed preflight.

This exercise used preinstalled assets on the development PC with image downloads disabled. Network-disconnected startup on another computer, full-site capacity, authorization and backup restoration still require separate evidence.

## Access preview (I2)

Schema 0031 adds local accounts, session digests and sign-in events. The packaged services require authentication. The worker receives a separate installation credential. Protect the state folder and restrict Docker access to trusted administrators. Keep this preview on a trusted local machine. Development configurations still allow unauthenticated access. Do not run a development API against an installed database.

Schema 0032 adds explicit operator camera assignments. After connecting recordings, open Operators in the administrator header. Choose a username, a password of at least 12 characters and the cameras the operator can view. New cameras require explicit assignment. To change access, select the existing username and save the new selection. Clearing every camera disables the account. Saving revokes previous sessions. New requests must sign in again. Already buffered video can remain visible until the page refreshes.

### Search and access checks (schema 0033)

Operators start with playback and coverage only. Select **Allow photo and text search on selected cameras** under **Operators** to grant investigation access. Existing operators stay playback-only until the administrator explicitly enables search.

| Action | Administrator | Playback operator | Search operator |
|---|---|---|---|
| Play footage and see indexed duration | All permitted sites | Assigned cameras | Assigned cameras |
| Plan and submit an indexed text, image or combined search | Yes | No | Assigned cameras only |
| Open a search result or evidence image | Yes | No | Own search within current assignments |
| Review journeys, export reports, browse shared history | Yes | No | No |
| Edit sites, maps, indexing, storage and accounts | Yes | No | No |
| Claim work or send AI outputs | No | No | No |

The worker authenticates separately. An operator gets access to a standard site through camera assignments. New cameras require explicit assignment. The search planner limits named locations and map connections to the assigned cameras. Search plans are private to their creator among operators. Changing assignments revokes the operator's sessions and previous plan access. Original recordings and administrators' review records are preserved.

Open **Access log** as the administrator to review the latest 100 access events. An allowed decision records authorization, not proof that an operation finished. The log includes account changes, sign-in events, denied operator actions and authorized changes. It does not record every playback read, downloaded file or browser print. Operator restrictions apply to application actions. They cannot prevent screenshots or copying content already displayed.

To repeat the check use a disposable site with two cameras. Grant one to two operators. Verify that only the assigned camera appears, that the second operator cannot reuse the first operator's plan, result or photo, and that a copied link for the other camera fails. Disable one account and check that its existing session is rejected. Use a separate administrator session to confirm the access events. Never use development endpoints to validate these checks.

This preview uses PowerShell. The [F3 installers after final review](../architecture/FINAL_RELEASE_IMPLEMENTATION_PLAN.md#cross-platform-installer-acceptance) will cover Windows, macOS and Linux. The current launcher uses Windows file locking and is only verified on Windows.

### I2 local verification evidence

- Upgraded a two-camera disposable PostgreSQL database and created an operator through the browser. Only Camera 0 appeared in coverage and the search plan. Its stream returned 206. Camera 1 returned 403. A follow-up retained the restricted scope. Disabling access rejected the previous session. The administrator could read denial events.
- Registered a six-second copy from Sequence 1 Camera 0 in a separate clean installation. The CPU worker completed tracking, appearance and semantic indexing. Text, image and combined searches each returned 20 candidates from the assigned camera. The photo used an existing result crop. This checks retrieval and permissions, not identification accuracy.
- An operator with identical grants could not read another operator's request, results or evidence image. Direct map publication, cache updates, cleanup, indexing changes and journey access were denied. A browser session could not claim worker jobs. Reusing a photo reference after logout and re-login failed. Unit tests also exercise idle and absolute photo expiry.
- The full unit run passed 382 tests. Three optional tests skipped because local CLIP weights, TrackEval and Ultralytics were unavailable to that test environment. Recheck permissions after backup restoration in I3 and again with the full site in I4.

## Connect synchronized recordings

1. In Setup, confirm the displayed recording folder. Use **Scan folder** directly, **Browse folder** for a subfolder or **Paste path** for a path inside the configured folder. The internal /archive path still works. If the drive is offline, reconnect it and check Docker sharing and read access.
2. Review camera names and recording dates. Use **Shared start time** only when the cameras started together. Enter the first frame's local time in the site timezone. This sets the timeline without adjusting drift or changing the files.
3. Open **Choose individual videos** to correct one start or exclude a recording. **Clear shared time** removes the group assignment. Check the selection before **Connect and start indexing**. A connected camera becomes searchable only as indexing finishes.
4. If the shared option is absent, check for a partial scan, multiple clips per camera, detected times, conflicting dates or files still being written. Resolve these separately. File modification and conversion dates are unreliable recording times.

### Local verification on 30 December 2026

On an isolated Windows package, eight six-second Sequence 1 extracts in separate camera folders produced identical previews from the Windows path and /archive. Edge tested the empty subfolder, group selection, clearing, individual overrides and exclusions. One confirmed import created eight cameras and eight recording revisions with zero failures. A rescan offered no duplicate import. The 390-pixel viewport had no horizontal overflow.

A separate simulated scan mixed a known timestamp, a conflict, a settling file, a changed file and two clips from one camera with three eligible cameras. Only those three received the group time. Clearing it kept the known selection. The registration check used services only. U3 measures full recording connection and worker readiness separately.
