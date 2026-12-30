# Milestone E release record and product review

**Decision on 24 December 2026** — Ready for a private walkthrough. Keep the original frontend active until both members sign off. Automated checks were performed by Codex on the local Windows Docker Desktop host. Neither human review has taken place here.

## Walkthrough

1. Start Docker Desktop and run **Start Cameras.cmd**. Once ready, run **Start Rehearsal.cmd**. Open [Review a release](http://127.0.0.1:15180/release). The review site uses the same local API and data as the regular site. Use a fresh session for approved test clips.
2. Upload permitted clips, process them, play, pause and seek. Check the labels and camera offsets. Use a completed indexed run for text search. Paste a permitted image, review the proposed crop, search and compare the rankings. Inspect a rejected association.
3. Lock a person and open Person Map. Check the order, returns, gaps, scores and uncertain links against the recorded observations. Play the journey. Cancel an export, reopen it and download the default PDF. Compare it with the map. Leave the original predictions unchanged and keep sealed examples closed.
4. Check the original and combined scores under Review a release. Try Offline replay. In the separate faculty view, read each case before revealing its annotated reference. Use only approved review cases.
5. Each member records their own results below. Repeat with a registered candidate and its matching original run when available.

| Reviewer | Build, session and run | Upload and playback | Text and paste | Lock, map and export | Fallback and issues | Decision and date |
| --- | --- | --- | --- | --- | --- | --- |
| Member A | Pending | | | | | |
| Member B | Pending | | | | | |

## Export handling

Export journey requires a locked person and version information. PDF and PNG show an ordered camera path with dashed inferred connections. CSV and JSON retain numeric values and missing times. JSON also includes the association records. A score is a ranking signal. The system supplies no calibrated probability of identity.

SCOUT exports are metadata only and restricted to academic review and closed demonstrations. For uploaded recordings with permission, preview the available stills before opting into PDF, PNG or an H.264 MP4 slideshow. MP4 requires browser encoding support and allows up to 60 visits. Use PDF for very long paths. Permission is self-attested. Keep restricted footage out of generic uploads.

The browser generates the files locally. The dialog expires after five minutes and the temporary download URL is revoked after ten seconds. Downloads persist until the recipient deletes them. The lock selects a person and provides no authentication. Use a trusted local machine. Multi-user access control and managed retention would be needed for wider deployment.

## Tested configuration

- Workspace based on `2d4005cfcc4ad197784620c7d8b78eb68552e233` with uncommitted changes. Review image `sha256:74fd42480066894449592966c9488bbd6fbd5172751d46e0d4361b1f88b46a4b`.
- Frozen SCOUT replay `55aedbc4-d552-451d-a7e6-c3ab90e323e3`, Person 237, four visits. Model `cd31251e9f8aa5739581525d2a8f7f69de5890ad79a073d416175a407acee1ec`. No second registered encoder was available.
- Isolated upload session `0f46968a-15a1-4a78-8447-face73deacb7`, run `62a5b877-3e70-4a3a-9523-868e55080cb2`. Cancel and retry completed. Clean Compose startup took about 42 seconds with cached dependencies and a fresh database migrated through 0005. The isolated stack was stopped with data retained.
- API, unit and database checks yielded 101 passes and three skips for optional Ultralytics, TrackEval and local CLIP dependencies. Chrome covered upload, playback, search, story, camera recovery, keyboard cancellation, mobile emulation, export and faculty reveals. Offline replay advanced from frame 8400 to 8401 with the isolated backend stopped.
- Run `web/tests/exports.py` and `web/tests/release.py` from the repository root with Playwright, Chrome, Pillow, PyAV and pypdf. They use the local approved replay and query fixture under `artifacts/ui-reference-a51913b`. The export checks compare live metadata and use a simulated single-camera upload for unknown times, CSV escaping, permission, embedded media and cancellation. Three MP4 checks decoded all nine expected frames, including two concurrent checks during playback.

## Product review

Search, lock and Person Map make it practical to inspect a proposed match and explain missing evidence. The most useful release feature is the ability to compare a report with the original observations and scores. The main risk is incomplete journeys.

| Saved automatic result | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| Appearance | 79.40% | 1.02% | 2.02% |
| Combined | 72.74% | 1.13% | 2.22% |

These scores describe the original replay with 1,939 tracks and 1,763 predicted groups. Combined scoring recovered slightly more links while losing precision. Do not rely on these groups for autonomous identification. The [Step 12 development evaluation](../../../docs/guides/match_review.md) uses a separate protocol. Prioritize measuring missed links and false merges on independent site data.

Two indexed text searches took 1.50 and 0.87 seconds. Pasted image searches took 22.01 and 23.02 seconds including retrieval, paste, detection, full image selection and embedding. Profile worker startup and model reuse before a time-sensitive demo. Eight synthetic camera streams had peak playback spread of 0.4 ms and zero drops in 447 frames during the concurrent export check. These local samples do not establish performance on other footage or hardware.

## Release hold and rollback

The [regular frontend](http://127.0.0.1:5173) remains on the captured image `scout7-web:before-e-2d4005c`. This machine's ignored `docker-compose.override.yml` pins it and resets the web build. Preserve both the override and image during review. Other checkouts need their own previous image and local hold. Explicit Compose file lists bypass the automatic override, so target only web-review with the commands below.

```powershell
docker compose --env-file artifacts/phase7.env -p scout7 -f docker-compose.yml -f compose.rehearsal.yml up -d --build --no-deps --wait web-review
docker compose --env-file artifacts/phase7.env -p scout7 -f docker-compose.yml -f compose.rehearsal.yml stop web-review
```

The first command rebuilds the preview. Record any new image ID before review. The second removes the preview from service. Return to the regular frontend without changing the database. The isolated rollback exercise restored the previous image and then resumed the preview. Run, people, topology, evaluation and playback responses retained the same SHA-256 digest `536A2BA37566BE99A41433061EAEFA5ED2503A02AF840C54F943A82127FBD627`. No promotion was performed.
