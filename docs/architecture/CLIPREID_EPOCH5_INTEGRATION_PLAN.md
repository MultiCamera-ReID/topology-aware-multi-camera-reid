# CLIP-ReID epoch 5 integration plan

**Code integration approved. Model choice pending.** Qualify the SCOUT epoch 5 visual encoder as an optional appearance model. Keep the frozen encoder available and selected by default. Merge tested support into main separately from choosing the installation default.

Work on `integration/clipreid-epoch5` from local `main` at `833dc44`. The separate `projectV3` checkout at `8fddab6` includes U3. Keep that feature change out of this branch. Run the combined regression in a disposable checkout before release. If main advances, integrate its latest changes into this branch and repeat affected checks before merge.

Follow [release steps I4 and A1–A5](FINAL_RELEASE_IMPLEMENTATION_PLAN.md) and the [SCOUT protocol](../guides/scout_clipreid_training_plan.md). The existing training is exploratory. Engineering and development-only verification can proceed in parallel. Record formal A3 qualification only after I4 and A1–A2. Leave the 48 test IDs, 10 faculty IDs and reserved Sequence 2 accuracy cases sealed until their designated evaluations.

## Evidence and boundaries

| Validation run | Rank-1 | mAP | Role |
|---|---:|---:|---|
| Frozen ViT-B/16 | 40.64% | 25.02% | Baseline and rollback |
| Stage 2 epoch 5 | 97.33% | 90.26% | Best observed checkpoint |
| Stage 2 epoch 30 | 90.37% | 79.04% | Resume state only |

These are reported crop scores on 187 queries from 42 validation identities. They do not establish archive accuracy. Keep the 1,280-dimensional normalized appearance interface, 512-dimensional semantic path, detection, tracking and topology rules unchanged during the comparison. No new training, backbone migration or destructive reindex is planned.

Each numbered step is a separate reviewable change or evidence checkpoint. Stop at a failed check and retain the frozen path. Keep all weights, crops, private logs, reports and indexes outside Git. Commit code, synthetic fixtures, tests and sanitized summaries only.

## 1. Inventory and verify the handoff

- [x] Provision the offline CPU worker, private artifacts directory, pinned CLIP checkout and base weights in the integration worktree. Record available space. Keep source archives unchanged.
- [x] Collect the two Kaggle output sets separately. Hash each original file and compare the two `stage2/best_visual.pt` copies. Confirm provenance against the trusted epoch 5 export. Investigate any difference before import. Preserve both histories, the original notebook versions and the Stage 1 digest. Never import either `latest.pt`.
- [x] Require epoch 5, batch 8, seed 42, 301-label map, matching Stage 1 digest, base configuration and metrics. Reconstruct the trainer digest from the exact notebook pause patch if needed. The patched script differs from stock training code. Verify the primary development manifest SHA-256 `e3a297ed67e90929af905a10e9705967e77ca5940c24649a411d835fe1239f38`. Use the extracted primary bundle with its original crop paths. Reject the pilot manifest.
- [x] Confirm 17,851 training rows, 561 validation rows and disjoint annotation IDs and crop hashes. Verify validation bytes and review near duplicates or label anomalies. Record the source commit, dependency versions and evidence hashes.

**Exit** — One trusted epoch 5 candidate and a reproducible input manifest. A digest derived only from an unverified download cannot establish provenance.

### Phase 1 evidence for 31 December 2026

- **Verified from the first export.** Epochs 1 through 5 are present. All 152 visual tensors in the best checkpoint are finite and exactly equal to the epoch 5 resume checkpoint. The model configuration, Stage 1 digest, primary manifest, label map and reconstructed pause patch match. The supplied continuation log contains 25 unique epochs, 6 through 30, and agrees with the exported epoch 5 metrics.
- **Data quality.** All 18,412 crop hashes and image decodes passed. No cross-split annotation ID, path or exact digest overlap was found. Screening reduced RGB thumbnails for nearest cross-split pairs, reviewing the validation contact sheets and sampling 96 training crops revealed background-only examples. Flagged three queries and four gallery crops for review across two validation IDs. This is a screening result, not exhaustive label certification. Preserve the original 187-query comparison. Before interpreting the scores, also report a paired sensitivity analysis excluding both flagged IDs from query and gallery for both encoders. Report coverage and ensure every remaining query has a cross-camera positive. Never substitute this analysis for the locked benchmark.
- **Environment.** Six tests passed across the SCOUT adapter and encoder selection suites with the synthetic roundtrip enabled. The isolated worker uses Python 3.11 and the CPU worker lock. About 7.4 GiB remained after staging. Only validation crops were materialized here. Training bytes were read from the primary ZIP. Private hashes, notebook provenance, review flags and package versions remain under `artifacts/incoming/epoch05/`.
- **Second export verified.** The complete 30-epoch history agrees with the first five records and the continuation log. Both exports have identical baseline metrics and identical SHA-256 digests for the selected epoch 5 weights. The second resume checkpoint has epoch 30, matching metadata and history, optimizer state and 152 finite visual tensors. Its visual weights differ from the selected model as expected. File hashes and the second history are stored privately under `artifacts/incoming/epoch30/`.

## 2. Reproduce the result before enabling archive use

- [x] Add a private offline verification command and fixture tests. The Kaggle run paused before the trainer's final reload block. Generate new reload evidence from actual inference. Do not substitute training logs for a reload report.
- [x] Strictly load trusted tensors on CPU first. Replay the frozen and tuned models on the same 187 queries and 374 gallery images with [the existing scorer](../../app/reid/metrics.py). Exclude same-camera candidates. Use the training validation transform, 256 × 128 RGB, normalized concatenated CLS and projection features. Check finite unit vectors and deterministic ordering.
- [x] Reproduce 76/187 and 182/187 Rank-1 hits, respectively. Compare mAP with 0.25019633726649537 and 0.9025963525350015 using the trainer's 0.00001 absolute reload tolerance. Log Rank-5, Rank-10 and per-query rankings. Investigate device or transform differences on the pinned environment before accepting any discrepancy.
- [x] Use the [existing importer](../../scripts/processing/import_encoder.py) with an explicit primary manifest. For example, from the worktree root with the worker environment active and the verified digest in `$expectedSha`:

```powershell
python -m scripts.processing.import_encoder artifacts/incoming/epoch05/best_visual.pt --sha256 $expectedSha --manifest artifacts/m17a/development.csv
```

- [x] Record the printed registry ID separately from the checkpoint and NPZ hashes. Reload via [registry.build](../../app/reid/registry.py) in a fresh process and compare scores and rankings against direct checkpoint inference. Verify idempotent import and refusal of corrupted, wrong-manifest, wrong-shape, nonfinite and resume files.

**Exit** — Saved reload report, model fingerprint and parity evidence. No running service has changed. Prioritize this step before spending more GPU time.

### Phase 2 evidence from the direct CPU replay

The [offline replay command](../guides/clipreid_checkpoint_handoff.md) uses the same primary manifest and cross-camera scorer for both encoders. The CPU run used the Python 3.11 worker with PyTorch 2.2.2. Raw vectors, per-query rankings and identifiers remain private.

| Validation pool | Encoder | Rank-1 hits | Rank-1 | Rank-5 | Rank-10 | mAP |
|---|---|---:|---:|---:|---:|---:|
| Original, 187 queries and 374 gallery images | Frozen | 76 | 40.64% | 73.80% | 81.82% | 25.02% |
| Original | Epoch 5 | 182 | 97.33% | 97.86% | 97.86% | 90.26% |
| Sensitivity, 177 queries and 354 gallery images | Frozen | 70 | 39.55% | 74.58% | 81.92% | 24.95% |
| Sensitivity | Epoch 5 | 173 | 97.74% | 98.31% | 98.31% | 90.43% |

Both original mAP values agreed with the GPU reports within 0.00001. The tuned encoder retained all 76 original first-place hits and corrected 106 misses. Five queries still missed at rank one. Removing both flagged identities on both sides left 40 validation identities and a similar advantage. This check cannot establish performance on unseen sites or full archives. No held-out cases were used.

The checkpoint digest recorded in the CPU reload report matches both exports. The registry archive hash, vectors, rankings and metrics were rechecked after receiving the continuation export. This is one replay of the shared checkpoint. The private registry returned the same fingerprint on two imports. In a fresh process, the registered encoder reproduced all 561 direct CPU vectors, rankings and metrics byte for byte. The private reload report records the model ID and archive digest. Sixteen distinct targeted tests passed across the replay, SCOUT adapter, retrieval and encoder suites, including the synthetic import rehearsal. The application registry and default remain unchanged.

## 3. Verify opt-in selection end to end

- [x] Exercise existing `ARCHIVE_REID_MODEL` handling in [search plans](../../app/api/search_plans.py). Set the registry ID only in the isolated candidate environment. Leave base controls on `base`. Verify API and worker processes resolve the same artifact after restart. Fix only demonstrated gaps.
- [x] Trace plan creation, processing, photo upload, on-demand work and search. Require query and gallery to use the same fingerprint and preprocessing. Preserve old frozen keys and pin in-flight plans across default changes. Reject missing or tampered encoders and incompatible vectors even when both dimensions equal 1,280.
- [x] Add positive and negative tests to [encoder selection tests](../../tests/unit/test_encoder_selection.py) and archive integration coverage. Include stale cache, mixed-model results and a text-only regression. Check that a real private import test ran separately from synthetic tests.

**Exit** — Frozen remains the default. A candidate plan can be created, resumed and queried without cross-model matches or silent fallback.

### Phase 3 evidence from isolated processes

Two fresh API and worker process pairs used the private Phase 2 registry. The API
created a tuned appearance key with the model ID recorded in the reload report.
The worker resolved that key and encoded the first SCOUT validation crop through
both photo and gallery paths. The two descriptors agreed within 1e-6. Maximum
absolute difference from the batched Phase 2 reference was 8.39e-8 or less on
both starts. This check reused the real import verified in Phase 2.

The [archive contract tests](../../tests/integration/test_archive_encoder.py)
use fake storage and an in-memory worker transport. They exercise plan selection,
default changes, submission after registration loss, gallery publication,
photo queries, incompatible vectors and stale worker caches. The targeted API
suite passed 70 tests. The optional synthetic checkpoint rehearsal passed
separately in the worker environment. Database and camera replay remain in Phase 4.

For the pilot, deploy the API first and then the worker. Mount the same private
registry read-only at `artifacts/encoders` in both processes. Set
`ARCHIVE_REID_MODEL` to the reload report's `model_id` only for the candidate.
Keep the control on `base`. After changing the default, restart the processes
and retain any registered encoders needed by outstanding plans. New plans use
the new default. Old plans retain their original appearance key and still check
the tracking, ranking and semantic versions that apply to the query.

## 4. Pilot two cameras, then eight

- [x] Before any service test, provision a disposable site, database, media cache and worker queue on isolated ports. Recheck free space before indexing. *(Provisioned isolated PostgreSQL 16 + `pgvector 0.8.6` on `127.0.0.1:15432` with Alembic `0033_search_access` and Docker network override `artifacts/epoch5_phase5b/network.local.yml`; verified live in Phase 5B.)*

- [x] Freeze the baseline cases, tracker outputs, selected crop digests, camera graph, candidate pools and review labels before comparison. Include absent people, similar clothing, small or occluded subjects and camera transitions. Predeclare acceptable false-match risk, latency and disk limits in the A1 record before reviewing candidate results.
- [x] Start with a small two-camera replay on a disposable archive. Reuse verified tracking and selected crops where available. Use separate appearance indexes keyed by encoder. Confirm equal eligible tracks, crop coverage and semantic work reuse. Measure additional disk per track and project the eight-camera cost before expansion.
- [x] Repeat on Sequence 1 cameras 0–7, frames 7800–9599 inclusive. *(Offline pipeline comparison completed on verified `phase51_full` tracking/crops; see [Phase 4 report](CLIPREID_EPOCH5_PHASE4_REPORT.md). Live PostgreSQL UI/transfer/corrections/restart replay remains pending Docker startup.)*
- [x] Compare both encoders first with appearance alone and then with identical topology settings. Report per-camera retrieval, false accepts and misses at matched operating points, false merges and splits, route recovery, p95 latency, throughput, peak memory and disk. Include paired uncertainty by identity. Treat text-only as a control and score combined search separately.

**Status — CONDITIONAL GO.** See [CLIPREID_EPOCH5_PHASE4_REPORT.md](CLIPREID_EPOCH5_PHASE4_REPORT.md). On `expansion_8cam` (`596` queries, `81` PIDs, `1,308` tracks), Epoch 5 improved Rank-1 from `48.66%` to `83.56%` (`+34.90 pp`, 95% CI `[+29.6, +40.4] pp`), mAP from `22.17%` to `73.67%` (`+51.50 pp`), and unseen non-split Rank-1 from `53.47%` to `83.69%` (`63/18/0` W/T/L overall). Combined topology association precision rose from `0.856` to `0.959` (`F1 0.074 → 0.234`, wrong transitions `16 → 10`). Uncalibrated raw-threshold absent-person FAR (`1/17 → 2/17` at `cos=0.70`) and live Postgres container replay remain open items for Phase 5. Two encoder-propagation gaps (`app/association/archive.py`, `scripts/evaluation/archive_association.py`) were fixed and verified with automated tests.

**Exit** — Comparable coverage, no mixed vectors, reproducible performance within the recorded budgets, and documented error review. If the sample cannot resolve a safety or accuracy concern, retain base for normal use.

## 5. Calibrate and rehearse rollback

- [x] Use development cases to calibrate model-specific similarity and rejection thresholds. Verify weak and tied matches, absent persons, conflicting references and undo. Keep uncertain suggestions review-only. Lock thresholds and report the selection rationale before any held-out scoring. *(Phase 5A offline calibration complete — see [CLIPREID_EPOCH5_PHASE5A_REPORT.md](CLIPREID_EPOCH5_PHASE5A_REPORT.md). Phase 5B live integration complete with **`CONDITIONAL GO TO PHASE 5C`**: verified live PostgreSQL 16 + pgvector `0.8.6`, real API/worker communication, real Epoch 5 & Frozen inference, calibrated policy enforcement, `auto_link_enabled=false`/`review_only=true`, fail-closed `503`, journey review + undo persistence, restart persistence, `m1_phase5b_check` `29/29`, and fixed a Windows `WinError 10053` drop bug on bodyless worker `POST` calls — see [CLIPREID_EPOCH5_PHASE5B_REPORT.md](CLIPREID_EPOCH5_PHASE5B_REPORT.md).)*
- [x] Rehearse a switch back to `ARCHIVE_REID_MODEL=base` for new plans. Restart affected services, reopen the preserved base index and replay the same queries. Verify original rankings, associations, semantic results and review history. Check that candidate jobs stay pinned or are explicitly stopped. Changing the default alone does not convert old indexes. *(Verified live in Phase 5C across `Frozen → Epoch 5 → Frozen → Epoch 5` on `scout_epoch5_phase4_db` with exact checksum/ranking preservation, live `SemanticEncoder` text & combined search, and `0` worker errors — see [CLIPREID_EPOCH5_PHASE5C_REPORT.md](CLIPREID_EPOCH5_PHASE5C_REPORT.md).)*
- [x] Simulate interrupted indexing and unavailable candidate files. Confirm clear failure, resumability and rollback without deleting source footage, checkpoints or the old index. *(Verified expired-lease recovery `attempt 1→2`, stale/duplicate/wrong-dim/non-unit/foreign-track rejection, in-flight pinning after default switch, live HTTP `503` on missing/malformed/missing-entry policies, and disposable-registry corruption & restore recovery — see [CLIPREID_EPOCH5_PHASE5C_REPORT.md](CLIPREID_EPOCH5_PHASE5C_REPORT.md).)*

**Exit** — Demonstrated rollback and no unresolved false-match regression. Record a promotion or hold decision with the exact IDs and thresholds. *(Phase 5C complete: **`CONDITIONAL GO TO PHASE 6`** — `base` remains default, Epoch 5 remains `auto_link_enabled=false` / review-only; sealed 48 held-out / 10 faculty / Sequence 2 evaluation and browser UI walkthrough remain in Phase 6.)*

## 6. Evaluate generalization and verify the application

- [x] Phase 6A. Compare the locked encoders on the 48 held-out identities without tuning on test results. *(Phase 6A M17b **48-ID held-out labelled crop test** complete — protocol locked at `096f17e`, no detected split overlap, **`GO TO PHASE 6B`**: Epoch 5 achieved **`95.69%` Rank-1 / `90.59%` mAP** vs Frozen **`37.07%` / `21.70%`** (`+58.62 pp` R1, `+68.89 pp` mAP, `47/0/1` ID W/T/L on mAP, `0/232` simulated wrong high-confidence accepts with a ground-truth-aware margin); see [CLIPREID_EPOCH5_PHASE6A_REPORT.md](CLIPREID_EPOCH5_PHASE6A_REPORT.md).)*
- [x] Phase 6B. Evaluate Sequence 2 separately. Record the verified cameras, label provenance, sampling method, gallery size and operational confidence results. Keep the 10 faculty identities reserved for demonstration. *(Complete — protocol locked at `9ed1b4f`, **`CONDITIONAL GO TO PHASE 6C`**: `2,631` crops across all `22` cameras, `637` Q / `1,874` gallery incl. `600` distractors, `120` simulated absent Q, weak automatic labels. Epoch 5 beat Frozen **`33.59%` vs `6.59%` R1** (`+27.00 pp`, `5.1×`, 95% CI `[+22.74, +31.26] pp`) and **`24.91%` vs `4.28%` mAP** (`+20.63 pp`, `5.8×`), including all `17` unseen cameras (`31.59%` vs `5.62%` R1). Operational (no-GT) policy cut wrong accepts `90 → 6` (`68.42%` prec at `2.98%` high coverage) and absent FAR `15/120 (12.50%) → 1/120 (0.83%)`; **`auto_link_enabled=false` remains mandatory** — see [CLIPREID_EPOCH5_PHASE6B_REPORT.md](CLIPREID_EPOCH5_PHASE6B_REPORT.md).)*
- [x] Phase 6B.1. [Diagnose the retrieval gap](CLIPREID_EPOCH5_PHASE6B1_REPORT.md). Matched galleries still show 89.52% vs 38.91% Rank-1. Carry independent error review into 6C and report the limitations in 6D. Keep epoch 5 review-only.
- [x] Phase 6B.2. [Cross-camera transfer diagnostics](CLIPREID_EPOCH5_PHASE6B2_REPORT.md). Sampled encoder replay passed. Visibility and annotation uncertainty remain material.
- [ ] Independent review. Adjudicate the blinded pairs, verify competitors and compare usable track cases before any automatic linking or retraining decision.
- [x] Phase 6C. [Browser and combined-branch rehearsal](CLIPREID_EPOCH5_PHASE6C_REPORT.md). Verified Epoch 5 in Chromium with real Sequence 2 footage from cameras 0 and 2, including playback, review, rejection, undo and history. See the [integration record](CLIPREID_EPOCH5_INTEGRATION.md) for the subsequent decision.
- [x] Phase 6C local integration checks passed. See the [integration record](CLIPREID_EPOCH5_INTEGRATION.md) for fresh and restored schema checks and both archive replay tests.

## 6D. Deferred until the team chooses its final model

When the final model is selected, write a self-contained chapter titled **Fine-tuning CLIP-ReID for topology-aware multi-camera person re-identification**. Deliver an editable, sanitized Markdown chapter in `docs/reports/CLIPREID_FINETUNING.md` with numbered tables, captioned figures, references and a short conclusion suitable for the main report. Keep private evidence outside Git. The team deferred this chapter for the current integration.

### Research question and method

- [ ] Explain the task for an examiner unfamiliar with ReID. Use a cross-camera search example to define a query, gallery, track and identity. Explain how viewpoint, lighting, occlusion and similar clothing challenge a general-purpose visual encoder. Use the frozen baseline to explain why the team investigated adaptation and what evidence would justify the effort.
- [ ] Draw the system pipeline from detection and tracking through crop selection, appearance embeddings, retrieval, topology and operator review. Mark the components changed by training, the separate text encoder and the decisions controlled by thresholds. Explain why a good retrieval rank alone cannot establish a correct journey.
- [ ] Describe SCOUT, camera and frame coverage, split construction, crop filtering, annotation quality, leakage checks and privacy protections. Tabulate images, identities, queries and gallery sizes by split. Explain the choice of cameras 0?7, limitations of automated labels elsewhere and why expanded training was deferred.
- [ ] Explain both training stages with a diagram. Identify learned and frozen parameters, losses and their purpose, preprocessing, sampling, batch sizes, optimizer, learning-rate schedule, epochs, hardware, runtime and checkpoint recovery. Verify values against the actual scripts, configurations and run histories. Plot recorded training losses and validation metrics separately. Explain the epoch 5 selection using the available validation checkpoints and document any interrupted run or missing evidence.

### Results and critical assessment

- [ ] Compare frozen and epoch 5 on identical inputs within each experiment. Present validation, eight-camera track retrieval, held-out Sequence 1 crop retrieval and Sequence 2 separately. Define Rank-k and mAP with an example. Provide denominators, absolute percentage-point changes, paired wins and regressions, uncertainty intervals where available and a labelled comparison chart. Explain differences in difficulty between protocols.
- [ ] Separate training gains from threshold and topology effects. Report false matches, missed matches, review coverage, latency and memory with sample counts. Contrast ground-truth-aware confidence diagnostics with decisions possible at inference. Explain the limits of closed-set testing for absent people. Include anonymized failure examples and the effect of uncertain labels.
- [ ] Answer **Was the model fine-tuned correctly?** Assess training integrity, reproducibility after checkpoint reload, identity separation, validation versus held-out performance and remaining generalization risks. Give separate verdicts on training correctness, retrieval improvement and readiness for automatic linking. State whether further training is justified and what evidence would change the decision.

### Evidence and sign-off

- [ ] Cite the original CLIP and CLIP-ReID papers, SCOUT documentation and the repository's training guide, locked protocols and phase reports. Map each result table to its source, revision and evaluation settings in a reproducibility appendix. Mark unavailable measurements explicitly.
- [ ] Cross-check every headline number against saved evidence. As a starting check, [Phase 6A](CLIPREID_EPOCH5_PHASE6A_REPORT.md) recorded 86 versus 222 correct first matches on 232 queries across 48 held-out identities, with mAP increasing from 21.70% to 90.59%. Limit this conclusion to same-site crop retrieval. Check that captions, units and citations survive insertion into the main report and remove identifying images, private paths and credentials.

**Exit** ? The team can explain why it fine-tuned the model, reproduce the comparison and defend the conclusion and limitations using the chapter alone.

## 7. Review, merge and release separately

- [x] Review the diff and integrate optional encoder support locally with base as default. The [integration record](CLIPREID_EPOCH5_INTEGRATION.md) covers metrics, installation, checks, limitations and rollback. No remote publication is included.
- [ ] Review reserved system cases and release criteria separately from the merge. Promote only if the criteria pass. Otherwise retain base and document the reasons.

**Done** — Main supports the verified candidate without forcing it on installations. The release record identifies the active encoder, compatible gallery, operating thresholds, evidence and rollback path.
