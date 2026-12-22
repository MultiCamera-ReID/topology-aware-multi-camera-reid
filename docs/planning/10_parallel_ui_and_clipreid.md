# Parallel plan for the UI redesign and CLIP-ReID training

Start from main at `0c598ce`, the working Phase 8 reference. Member A owns the UI, application fixes and integration. Member B owns GPU execution, prompt learning and visual fine-tuning. Each can proceed without waiting for the other's branch. Stage 2 depends on the completed Stage 1 prompt checkpoint. Both stages can overlap with UI development.

## 1. First working session

| When | Member A, application workstation | Member B, training environment |
|---|---|---|
| Start together | Record the current run, model ID, graph ID, metrics and screenshots privately. Agree which UI changes matter most for the demonstration. | Record the runner checksum and source revision. Confirm access to private storage and a GPU job that can run both Python entry points and return files. |
| Work independently | Create the UI branch. Sketch the new screen flow and complete one working path from replay to a selected person's journey. | Verify the handoff archives, environment, data loaders, synthetic backward pass and smoke test. Start Stage 1 after these checks pass. |
| During Stage 1 | Implement replay controls, camera views, navigation and person selection. Keep the application usable after each merge. | Monitor prompt learning, verify resume and preserve the prompt checkpoint and feature cache. |
| During Stage 2 | Finish search, comparison, metrics, faculty views and small fixes. Test the empty, offline and failed states. | Monitor training, validate every five epochs and select the checkpoint with highest validation mAP. |
| Before integration | Rehearse the redesigned app with the frozen model and record a second baseline if application logic changed. | Verify the exported checkpoint from a fresh process. Return the private result bundle and checksum. |
| Together | Import the candidate and run small then full validation. | Independently verify provenance and review changed rankings, errors and resource use. |

These are milestones, not GPU runtime predictions. If the UI finishes first, A can automate validation comparisons and prepare the E1–E6 protocol. If training finishes first, B can verify reproducibility and keep the checkpoint private until integration.

## 2. Git and ownership

Both members start in their own checkout. Run the first two commands together, then create only your own branch.

~~~bash
git switch main
git pull --ff-only origin main
git rev-parse HEAD
~~~

| Owner | Branch command | Files |
|---|---|---|
| A | `git switch -c feature/ui-redesign` | `app/ui/`, UI tests, walkthrough and UI Docker settings |
| B | `git switch -c feature/clipreid-training` | `scripts/training/`, training checks, training documentation and sanitized experiment notes |
| A after handoff | `git switch -c feature/encoder-validation` from updated main | Integration tests, validation automation and comparison reports |

- Commit one working change at a time. Stage named files, review `git diff --cached`, then use `git push -u origin HEAD`. Open a small pull request and have the other member review it. Merge independent UI changes without waiting for training.
- Use `git fetch origin` and `git merge origin/main` in the development checkout to pick up merged changes. Keep the active GPU job in a separate, fixed directory. Record the actual code and package hashes used, even if main advances.
- A owns API changes. Agree on changes to `app/api/contracts.py`, `app/reid/`, `configs/models.yaml`, preprocessing or data manifests together. Prefer additive fields with compatibility tests. If B changes training code, rebuild and verify the runner before a new experiment. Preserve the earlier run.
- Keep images, weights, private logs, local credentials, database dumps and generated caches out of Git. B needs the approved training package only. No full SSD or production database copy is necessary.

## 3. Member A checklist

Use the [Phase 8 walkthrough](../guides/phase_8.md) as the regression checklist. The redesign details remain yours to choose. For each requested change, record the screen, current problem, expected behaviour and one test. Separate visual edits from changes that could affect results.

- [ ] **A1. Preserve the reference.** Keep the current Docker database volume, frozen run and artifacts. Record the Git SHA and API responses for evaluation, topology and one known query. Use the saved validation run at frame 8400, cameras 1 and 2. Capture the selected track key, ranked matches and journey before editing.
- [ ] **A2. Redesign the main flow.** Build the new layout, navigation and run selector. Preserve run status, recovery, model version and visible distinction between recorded output, active jobs and annotated references. Verify changing runs clears stale selection.
- [ ] **A3. Replay and investigation.** Keep synchronized stepping, play/pause, camera-specific times, boxes and stable anonymous colours. Follow a selected person into the ranked gallery, rejected candidates, side-by-side appearance and topology scores and ordered journey. Verify the same query still returns the same results.
- [ ] **A4. Research and faculty views.** Preserve coverage, performance, graph, encoder comparison and offline playback. Keep reference answers hidden until reveal. Test the three reserved cases, missing media, empty results, unavailable backend and restart.
- [ ] **A5. Small fixes.** Put each functional fix in its own commit with a regression test. UI-only changes should leave predictions unchanged. Version changes to detection, tracking, crop selection, topology, thresholds, scoring or evaluation separately. Compare encoders on identical inputs and settings. A change to selected crops requires a new matching frozen baseline.
- [ ] **A6. Rehearse.** Both members follow the guide on the presentation machine, including processing a validation job, search, comparison and restart. Record reviewers, timings, run IDs and issues in [Phase 8 results](phase_8_results.md). Preserve the frozen version for rollback.

On the existing Windows workstation, use the existing stack and test environment.

~~~powershell
.venv/Scripts/python.exe -m pytest tests/unit/test_streamlit_ui.py -q
docker compose --env-file artifacts/phase7.env -p scout7 up -d --build --no-deps --wait ui
docker compose --env-file artifacts/phase7.env -p scout7 ps
~~~

Check [connected review](http://127.0.0.1:8577) and [offline replay](http://127.0.0.1:8577/?offline=1). The UI-only command assumes a healthy backend. For backend changes, run the [Phase 7 service and database checks](../guides/phase_7_api.md) and rebuild the affected services. Keep the same Compose project name and volume.

## 4. Member B checklist

Follow the [GPU quick start](../guides/clipreid_gpu_walkthrough.md) for the private kit, setup and training.

- [ ] **B1. Resolve GPU access.** Confirm permission for the selected private host, persistent storage, NVIDIA GPU and Python 3.11 shell access.
- [ ] **B2. Verify the handoff.** Check the private training kit against its SHA256 file. Keep the 301 training and 42 validation identities separate. Exclude the sealed test and faculty partitions.
- [ ] **B3. Preflight.** Verify CUDA, loaders, finite losses and gradients, tiny-subset learning and recovery. Measure peak memory. Start with batch 16. If necessary, follow the guide's fresh-run procedure for batch 8. Never initialize full training from smoke-test weights.
- [ ] **B4. Learn prompts.** Freeze the CLIP encoders and run Stage 1 for 120 epochs. Verify reload, prompt shape `[301, 4, 512]`, label map, manifest and weights. Preserve `artifacts/scout/stage1/latest.pt` and the matching feature cache. This checkpoint feeds Stage 2.
- [ ] **B5. Fine-tune the visual encoder.** Run Stage 2 for 60 epochs on the matching Stage 1 outputs. Log losses, Rank-1/5/10, mAP, memory and elapsed time. Select by validation mAP. A changed Stage 1 invalidates downstream Stage 2 resume files.
- [ ] **B6. Export.** Confirm epoch 60 in history, verify reload and compare embeddings on fixed validation crops in a fresh process. Document tolerance, preprocessing, seed, hardware, batch, selected epoch, source hashes and limitations. Return `clipreid-result.tar.gz` and its checksum privately per the guide, including `best_visual.pt`, `reload.json`, histories, configuration and logs. Retain resume files on approved storage.

## 5. Integration and decision

1. A verifies the bundle and checkpoint checksums with B. Use the [Phase 7.1 handoff](../guides/phase_7_1_encoder_handoff.md) to import the trusted Stage 2 checkpoint as a separate encoder. Preserve the frozen default and its vectors.
2. Re-encode the two-camera validation job first. On this workstation use parent `044d3db5-1392-4498-ab77-4e1cb901391f`. Verify compatible 1,280-dimensional embeddings, independent model and run IDs, search, journeys and comparison output. Keep the SSD connected for SCOUT scoring.
3. Repeat on the eight-camera validation parent `55aedbc4-d552-451d-a7e6-c3ab90e323e3` if the original inputs remain unchanged. Reuse detections, tracklets and selected crops. Record both child run IDs. A fresh database will have different IDs.
4. Compare retrieval Rank-1/5/10 and mAP separately from automatic association precision, recall, F1, assignment F1, false merges, splits, per-camera-pair regressions and runtime. Check the redesigned UI against both models. A better validation mAP alone does not establish better tracking.
5. Review results jointly. Keep the frozen default if the candidate fails compatibility or the agreed validation criteria. For rollback select the original run. Preserve both reports, including negative results. Lock the full benchmark protocol before opening the sealed test under [Phase 9](08_scout_clipreid.md).

## 6. Daily handoff

Each member posts a short update in the project tracker with branch and commit, completed checks, current blocker, next action and any shared-file changes. B adds stage, epoch, last valid checkpoint and peak VRAM. A adds the reviewed screen and validation run ID. Keep all private files outside the tracker.

This parallel work is complete when the redesigned UI passes the frozen regression and rehearsal, B supplies a verified checkpoint, and both members record the matched validation comparison and model decision. The sealed research evaluation remains a separate milestone.
