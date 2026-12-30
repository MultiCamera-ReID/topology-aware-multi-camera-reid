# Train SCOUT CLIP-ReID on a private Linux GPU

## 1. Quick start

**Before paying for a server**, confirm that your SCOUT access permits processing on that host. If third-party hosting is not approved, use an authorized local GPU machine. The ZIP contains private person crops. Keep it off public links, Git and shared storage.

**Choose a machine.** A practical target is one NVIDIA RTX 3090 or 4090 with 24 GB VRAM, 32 GB system RAM and 50 GB free persistent disk. These are planning recommendations. Actual peak memory and runtime have not been measured. Use x86-64 Linux, a working NVIDIA driver for the locked PyTorch 2.5.1 CUDA 12.4 stack, Python 3.11 with venv, Bash, git, unzip, flock, tmux and package download access. Choose a terminal or SSH image. Avoid ephemeral storage. Check the hourly GPU and persistent disk prices first.

**Check the machine first.** Run these commands in a Linux terminal. Resolve missing tools or driver errors before starting.

~~~bash
nvidia-smi
python3.11 -c "import venv, ensurepip"
which git unzip flock tmux sha256sum tar
pwd
df -h .
~~~

**Transfer just two files.** From the laptop's `artifacts/gpu-kit/` folder, upload `scout-gpu.zip` and `scout-gpu.zip.sha256` through the host's private file manager or SFTP to a new directory on the persistent disk. Keep the checksum on your laptop for comparison. Use the terminal in that directory. The bundle contains all 5,121 development crops, model weights and project code. Python packages install during setup.

**Verify and start.** Run the following in order. Stop if verification fails. If the verification passes, the last command opens a persistent terminal.

~~~bash
umask 077
sha256sum -c scout-gpu.zip.sha256
unzip -q scout-gpu.zip -d training
cd training
bash scout_gpu.sh host
tmux new -s scout
~~~

Inside tmux, start the full workflow with one command.

~~~bash
bash scout_gpu.sh run 16
~~~

It checks the package, sets up the environment, runs smoke tests, learns prompts for 120 epochs, fine-tunes the image encoder for 60 epochs and exports the best validation checkpoint. Stay for the first batches to check available GPU memory and loss. Running the manual commands later in this document is optional.

**Disconnect and resume.** Press Ctrl+B, release both keys, then press D. Reconnect with `tmux attach -t scout`. Detaching keeps the job running and billable. Stopping the server ends the process. If it stopped, return to the same persistent `training/` directory and run `bash scout_gpu.sh run 16` again. Keep the same batch size. Do not unzip again. For memory errors see section 8.

**Collect and stop.** Wait for the result archive and checksum. From `training/`, verify the matching pair below. If you have multiple exports, select the exact timestamp instead of the wildcard.

~~~bash
sha256sum -c clipreid-result-*.tar.gz.sha256
ls -lh clipreid-result-*
~~~

Download both result files. On Windows, compare the first value in the checksum file with the hash printed by `Get-FileHash .\clipreid-result-<timestamp>.tar.gz -Algorithm SHA256`. Keep private recovery checkpoints separately if needed. Follow section 11 for integration. Once the download is verified, stop the rental, remove private data according to the approved retention rules and check for remaining storage charges.

**Local rebuild only.** The existing package is ready for transfer. To rebuild after code changes, run `.venv-main/Scripts/python.exe -m scripts.training.build_gpu_kit` at the provisioned Windows repository root. It replaces the local kit and checksum. Keep earlier experiment copies separately.

## 2. Understand the training sequence

~~~text
Pretrained CLIP ViT-B/16 and SCOUT training crops
    |
    v
Stage 1   Learn four context vectors per identity over 120 epochs
    |
    v
Verified prompt checkpoint and frozen text prototypes
    |
    v
Stage 2   Fine-tune the visual encoder over 60 epochs
    |
    v
Select by validation mAP and verify reload
    |
    v
Export best_visual.pt and register a separate inference model
~~~

Stage 2 depends on the completed Stage 1 checkpoint. UI development can run throughout both stages using the existing frozen encoder. Keep the training directory fixed even if the application branch changes.

## 3. Use the prepared SCOUT split

| Partition | Sequence 1 frame interval | Identity labels | Images supplied |
|---|---|---:|---:|
| Training | 0 through 7799 | 301 | 4,560 |
| Validation | 7800 through 9599 | 42 | 561 |
| Sealed test | 9600 through 11399 | 48 | 0 |
| Closed faculty demonstration | 11400 to sequence end | 10 | 0 |

The pilot uses annotated person crops across eight cameras. It excludes identities spanning split boundaries, samples every fifth frame and retains fully contained boxes at least 20 pixels wide and 64 pixels tall. Eligible identities appear in at least two cameras with three eligible samples per view. The prepared split separates annotation IDs. Annotation errors can still exist.

- Training labels run from 0 through 300. Preserve the manifest, original identity, camera, frame, path and checksum fields.
- Validation has 187 query images and 374 gallery images. Exclude same-camera candidates for each query. Use validation for checkpoint selection only.
- Keep the existing split. Avoid automatic random image splitting, tracker labels and any test or faculty examples. Only the prepared packages are needed. Keep the full SSD local.

## 4. Kit contents

The outer archive contains four inner ZIPs, the launcher, both guides and SHA256SUMS. The launcher checks these files and extracts the inner archives automatically. No repository clone or SSD connection is needed on the training machine.

| File | Approximate size | Purpose |
|---|---:|---|
| `clip-vit-b16.zip` | 351 MB | Pretrained visual and text model |
| `clipreid-runner.zip` | 5.1 MB | Project scripts, dependency lock, manifest and pinned CLIP-ReID reference |
| `scout-train.zip` | 56.9 MB | Training crops |
| `scout-validation.zip` | 6 MB | Validation crops |
| `clipreid_finetuning.md` | 11 KB | Original manual training guide |
| `SHA256SUMS` | Under 1 KB | Checksums for all other kit files |
| `scout_gpu.sh` | Small | Linux launcher |
| `START_HERE.md` | Small | This operator walkthrough |

### Implementation map

| Repository path | Role |
|---|---|
| `app/datasets/scout.py` | SCOUT dataset adapter |
| `scripts/setup/check_training.py` | CUDA availability and gradient check |
| `scripts/training/check_loaders.py` | Data loaders, shapes and sampling |
| `scripts/training/learn_prompts.py` | Prompt learning |
| `scripts/training/finetune_image_encoder.py` | Visual fine-tuning, validation and best-checkpoint selection |
| `scripts/training/scout_gpu.sh` | Launcher copied next to the ZIPs |
| `scripts/processing/import_encoder.py` | Inference checkpoint importer on the application workstation |
| `docs/guides/clipreid_checkpoint_handoff.md` | Integration and comparison instructions |

## 5. Operator quick reference

Use an approved private Linux session with Bash, Python 3.11 including venv and pip, Git, unzip, tar, sha256sum, flock, nvidia-smi and approved package access. Use a persistent job that can survive a browser disconnection. The launcher honours an existing CUDA_VISIBLE_DEVICES assignment and otherwise uses GPU 0.

The following manual sequence is an alternative to the automatic run. Choose one route. Run each command separately in the extracted directory and stop at the first failure. Setup runs once in a fresh directory.

~~~bash
bash scout_gpu.sh verify
bash scout_gpu.sh setup
bash scout_gpu.sh check
bash scout_gpu.sh stage1 16
bash scout_gpu.sh stage2 16
bash scout_gpu.sh export
~~~

### Verify and install

`verify` should print OK for all four archives and the original guide. On a mismatch, obtain a trusted replacement. Do not edit the checksum list to bypass the check.

`setup` verifies the inputs again, creates `scout-run/`, extracts the archives, restores the bundled Git reference, creates `.venv-training`, installs `requirements-training.lock`, runs pip check and prepares logs. It expects reference revision `eb1898b72c882875f478bebfc6d41644eece0a5d`.

~~~text
scout-run/
  .venv-training/
  app/
  artifacts/
    clip_reference/
    scout/
  configs/
  logs/
  models/ViT-B-16.pt
  scripts/
~~~

Remain in the parent directory when using the launcher. It enters the working directory and activates the environment for you. If setup fails, retain the error and use a clean destination for the retry. Preserve any existing checkpoints.

### Check GPU, data and training code

`check` records GPU details and installed packages, verifies a CUDA backward pass, checks data loaders, runs a synthetic Stage 2 gradient test and performs a four-image Stage 1 smoke test.

Look for these results in the terminal and under `scout-run/logs/`.

~~~text
CUDA backward pass OK
queries, classes, cameras: 187 301 8
Synthetic Stage 2 backward OK
Reload verified cuda
~~~

The loader checks batches shaped `[16, 3, 256, 128]` and four identities with four images each for Stage 2. Smoke outputs live under `artifacts/scout/smoke/`. Never initialize full training from them. The synthetic test alone cannot confirm full-model memory use. Measure real batches, confirm tiny-subset learning and verify restart before committing to an unattended run.

## 6. Stage 1 — Prompt learning

Run `bash scout_gpu.sh stage1 16`. The underlying training command inside the prepared environment is `python scripts/training/learn_prompts.py --train --batch 16`. Use the launcher consistently so it records the prompt checksum required for Stage 2.

The image and text encoders remain frozen. The trainer caches image features and learns continuous context vectors in the prompt template “A photo of a X X X X person.” Each X represents a learned vector. A bidirectional image-text objective aligns the features with prompts for the same identity.

| Setting | Value |
|---|---|
| Training data | 301 identities, 4,560 crops |
| Epochs and starting batch | 120 epochs, batch 16 |
| Optimizer and base learning rate | Adam, 0.00035 |
| Schedule | Five warm-up epochs followed by cosine decay |
| Prompt dimensions | Four vectors of 512 values per identity, shape `[301, 4, 512]` |
| Seed | 42 |

Outputs under `scout-run/artifacts/scout/stage1/` include `features.pt` for cached features, `latest.pt` for learned prompts and optimizer state, and `history.jsonl` for epoch loss and learning rate.

**Proceed when** epoch 120 completes with finite losses and gradients, reload succeeds and `scout-run/logs/prompts.sha256` exists. Preserve the entire stage directory. The visual encoder is still frozen at this point.

## 7. Stage 2 — Visual encoder fine-tuning

Run `bash scout_gpu.sh stage2 16`. The underlying command is `python scripts/training/finetune_image_encoder.py --train --batch 16`.

The trainer verifies the completed Stage 1 checkpoint, prompt shape, label map, data manifest, source revision and base weights. It creates frozen text prototypes, then updates the visual encoder and identity heads using smoothed identity classification, batch-hard triplet loss and image-to-text classification.

| Setting | Value |
|---|---|
| Epochs | 60 |
| Starting batch | 16 images, four identities with four samples each |
| Optimizer and base learning rate | Adam, 0.000005 |
| Schedule | Ten warm-up epochs and decay after epochs 30 and 50 |
| Input and precision | 256 × 128 pixels, FP32 |
| Inference descriptor | 1,280 normalized features |
| Validation | Every five epochs |
| Selection | Highest validation mAP, earliest checkpoint on ties |

| File under `scout-run/artifacts/scout/stage2/` | Purpose |
|---|---|
| `latest.pt` | Resume training with optimizer and classifier state |
| `best_visual.pt` | Selected visual encoder for application integration |
| `history.json` | Training loss and validation metrics |
| `reload.json` | Selected epoch, metrics, SHA-256 and peak reserved GPU memory |

**Proceed when** history reaches epoch 60 and the selected checkpoint reloads successfully with validation mAP within 0.00001 of the recorded best. The selected epoch can be earlier than epoch 60.

## 8. Monitor and recover

From a second terminal in the same parent directory, use the relevant command.

~~~bash
watch -n 2 nvidia-smi
tail -f scout-run/logs/stage1.txt
tail -f scout-run/logs/stage2.txt
~~~

Record GPU model, free and peak memory, utilization, epoch duration, total elapsed time, loss, learning rate, batch size, validation metrics, interruptions and selected epoch.

| Situation | Action |
|---|---|
| Connection drops | Check whether the job is still running. Avoid concurrent writers. If stopped, rerun only the interrupted stage with the same batch size in the original directory. The trainer restores its last completed epoch. |
| GPU out of memory | Check for competing jobs. Preserve the affected stage directory outside its original location. Start that stage fresh with `bash scout_gpu.sh stage1 8` or `bash scout_gpu.sh stage2 8`. Keep the verified Stage 1 outputs when retrying Stage 2 alone. |
| Stage 1 is replaced | Archive the old downstream Stage 2 outputs before starting Stage 2 again. Prompts, manifests and data caches must match. |
| Hash, gradient, label map, prompt shape or reload check fails | Stop, preserve logs and diagnose the mismatch. Keep the last known valid run available. |
| No custom job option | Ask the administrator to run this guide or arrange an approved alternative GPU host. |

## 9. Compare validation results

The recorded frozen encoder reference is in `artifacts/scout/pilot_frozen.json`. Fill the final column using the selected checkpoint's `reload.json`. Multiply ratios by 100 for percentages.

| Annotated crop retrieval metric | Frozen model | Fine-tuned model |
|---|---:|---:|
| Rank-1 | 40.64% | Pending |
| Rank-5 | 73.80% | Pending |
| Rank-10 | 81.82% | Pending |
| mAP | 25.02% | Pending |

Use identical queries, gallery and camera exclusions for both models. These scores measure annotated crop retrieval. Evaluate automatic tracking and association F1 separately. Report regressions as well as improvements.

## 10. Export and return the model

Run `bash scout_gpu.sh export`. The launcher verifies the 60-epoch history, checkpoint digest, selected epoch and reload mAP. It writes a timestamped result archive and a matching checksum file in the parent directory.

~~~text
clipreid-result-<timestamp>.tar.gz
clipreid-result-<timestamp>.tar.gz.sha256
~~~

The archive contains logs, both training histories, frozen validation metrics, model configuration, `best_visual.pt` and `reload.json`. Review logs for sensitive details before transfer. Return the two files through the approved private channel. Confirm the archive checksum independently. Keep recovery checkpoints and cached features private. Exclude raw footage, training images and credentials.

## 11. Integrate on the application workstation

1. Verify the result checksum before extracting the trusted archive. On Linux, run `sha256sum -c clipreid-result-<timestamp>.tar.gz.sha256` in the directory containing both files, substituting the actual filename.
2. Copy the extracted `best_visual.pt` and `reload.json` from `artifacts/scout/stage2/` into the application's private `artifacts/incoming/` directory. Leave the original ViT-B/16 weights intact.
3. Follow `docs/guides/clipreid_checkpoint_handoff.md` to register the new model. Verify fresh-process reload and equivalent embeddings on fixed validation crops within a documented tolerance.
4. Re-encode a small saved validation run first. Then evaluate all eight validation cameras using the same detections, tracks and crops. Keep each model's embeddings in its own run. Connect the SCOUT SSD for scoring.
5. Compare retrieval results, association metrics, false merges, splits, journeys and runtime. Preserve the frozen application until both members review the evidence. Keep the sealed test closed until the final evaluation protocol is locked.

## 12. Completion record

- [ ] GPU operator and authorized storage confirmed.
- [ ] Archive integrity and setup verified on the server.
- [ ] CUDA, data loaders, smoke tests and recovery verified.
- [ ] Stage 1 completed through epoch 120 and prompts reloaded.
- [ ] Stage 2 completed through epoch 60 and best checkpoint reloaded.
- [ ] Selected epoch, Rank-1/5/10, mAP, runtime and peak GPU memory recorded.
- [ ] Result archive and checksum returned privately.
- [ ] Fresh-process inference and matched validation comparison completed.
- [ ] Both members recorded the decision to retain or replace the frozen default.
