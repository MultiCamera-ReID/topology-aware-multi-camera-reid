# Member B's CLIP-ReID fine-tuning guide

**Goal** is to train a separate SCOUT-adapted ViT-B/16 image encoder while Member A continues the application. Return the selected encoder, reproducibility records and a validation comparison. Leave the deployed frozen encoder, its gallery and the Phase 6 database untouched.

## 1. Choose a private GPU host

Use the [quick start](clipreid_gpu_walkthrough.md) for the single ZIP and automated launcher. The manual steps below are an alternative for an authorized Linux machine. Use one NVIDIA GPU with a working CUDA driver and persistent storage. Start with batch 16. Measure actual GPU memory and runtime.

## 2. Files and permissions

Use the extracted private training kit. The SCOUT README restricts redistribution and requires attribution. Only work in an authorized academic environment with access limited to approved project members. Confirm permission for teammate and server access before transfer. If direct sharing is not permitted, use an independently authorized dataset copy or have the authorized operator run the job in place. Keep footage, crops, labels, weights, logs and checkpoints off Git, public drives and public model hubs. Retain the supplied README and CLIP license.

| File | Contents and purpose |
|---|---|
| `clip-vit-b16.zip` | Base model file `models/ViT-B-16.pt` and CLIP license.  |
| `scout-train.zip` | Only the 4,560 training crops, train.csv, label_map.json and SCOUT terms. Use this for the **training** dataset slot. |
| `scout-validation.zip` | 187 query and 374 gallery crops, query.csv, gallery.csv and terms. Use for separate evaluation only. |
| `clipreid-runner.zip` | Pinned source bundle, trainer, adapter, setup checks, dependency lock, combined development index, validation baseline and guide. This is code, not model weights. |
| `SHA256SUMS` | Integrity manifest for the four archives and guide. |

The older `artifacts/scout-stage1.zip` mixes training and validation files with code and weights. Do not use it as a dataset upload. All four new ZIPs unpack into one project tree on the Python route.

## 3. Locked split for this experiment

Sequence 1, cameras 0 through 7. Intervals use original frame numbers with exclusive upper bounds. This is the existing curated pilot subset, not all SCOUT frames.

| Partition | Frame interval | Annotation IDs | Export |
|---|---|---:|---|
| Training | [0, 7800) | 301 | 4,560 crops |
| Validation | [7800, 9600) | 42 | 561 crops |
| Test | [9600, 11400) | 48 | None |
| Closed faculty demonstration | 11400 to sequence end | 10 | None |

These are annotation IDs. Distinct labels cannot guarantee that a person was never assigned two IDs. The pilot excluded identities spanning boundaries, retained fully contained boxes at least 20 by 64 pixels, sampled every fifth frame and required at least two cameras with three eligible samples each. Each eligible view contributes three crops. Validation uses the first as query and the other two as gallery. Exclude every same-camera candidate during retrieval.

Train labels are contiguous 0 through 300. Keep the raw PID, camera, frame and SHA-256 columns. Paths are relative to `artifacts/scout/`. The runner reads development.csv and checks every crop. The train, query and gallery CSVs show the same records in separate roles. Do not auto-split by image, mix validation into training, use tracker predictions as labels or request the test and faculty footage. The 1,308 Phase 5.2 descriptors are not training images.

## 4. Approved GPU workflow

These commands are for an operator or a private Linux shell with Python 3.11, Git, unzip, pip package access and persistent storage. They cannot be pasted into upload fields. Run them from the directory containing the four ZIPs, the guide and SHA256SUMS. Use an empty destination and keep about 30 GiB free as a starting allowance. Both dataset ZIPs contain the same README.

```bash
set -euo pipefail
umask 077
sha256sum -c SHA256SUMS
mkdir scout-run
for f in clip-vit-b16.zip clipreid-runner.zip scout-train.zip scout-validation.zip
do
  unzip -n -q "$f" -d scout-run
done
cd scout-run
git clone artifacts/clip_reference.bundle artifacts/clip_reference
git -C artifacts/clip_reference rev-parse HEAD
python3.11 -m venv .venv-training
source .venv-training/bin/activate
python -m pip install -r requirements-training.lock
python -m pip check
export CUDA_VISIBLE_DEVICES=0
mkdir -p logs
nvidia-smi | tee logs/gpu.txt
python -m pip freeze > logs/packages.txt
python scripts/setup/check_training.py | tee logs/preflight.txt
python scripts/training/check_loaders.py | tee logs/loaders.txt
python scripts/training/finetune_image_encoder.py | tee logs/synthetic.txt
python scripts/training/learn_prompts.py | tee logs/smoke.txt
```

Stop on a mismatch. Expected Git revision is `eb1898b72c882875f478bebfc6d41644eece0a5d`. Require a CUDA backward pass, 187 queries, 301 classes, 8 cameras and batches shaped [16, 3, 256, 128]. Stage 2 without --train tests synthetic gradients. Stage 1 without --train runs a four-image smoke check. Its output under smoke/ is never a training checkpoint.

### Stage 1 - Learn identity prompts

```bash
python scripts/training/learn_prompts.py --train --batch 16 2>&1 | tee -a logs/stage1.txt
```

This freezes the CLIP encoders, caches training features and learns four context tokens per training identity. Adam uses a 0.00035 base rate, five warmup epochs and cosine decay through epoch 120. Require finite losses, epoch 120 and a successful reload. Keep `artifacts/scout/stage1/` intact. The latest.pt file is a prompt checkpoint, not the final encoder.

### Stage 2 - Update the image encoder

```bash
python scripts/training/finetune_image_encoder.py --train --batch 16 2>&1 | tee -a logs/stage2.txt
```

This project implementation checks the full Stage 1 checkpoint, prompt shape [301, 4, 512], label map, manifest, base weights and source revision. It generates frozen text prototypes and trains the visual encoder and identity heads. Batch 16 uses four identities with four samples each. Training runs for 60 epochs using Adam, full precision, a 0.000005 base rate, ten warmup epochs and decay after epochs 30 and 50. The objective combines smoothed identity classification, batch-hard triplet and image-to-text classification. Seed 42 is used with epoch-specific reseeding.

Every five epochs the trainer evaluates cross-camera retrieval using normalized 1,280-dimensional descriptors. Highest validation mAP wins. Keep the earliest checkpoint on ties. At the end the trainer reloads the selected visual weights and checks mAP again. Validation is for selection only. No automatic improvement is guaranteed.

## 5. Recovery

- After a disconnection, check for a running job first. Reconnect to the same working directory, activate the environment, set CUDA_VISIBLE_DEVICES and rerun only the interrupted command with its original batch size. Each training stage saves the last completed epoch. Avoid two writers to the same directory.
- For out-of-memory errors, check for other GPU users. If needed, start the affected stage in a fresh directory with --batch 8. Preserve the previous stage folder elsewhere first. Replacing Stage 1 also invalidates its downstream Stage 2 checkpoints. Do not mix caches, manifests or batch settings.
- If a hash, label map, prompt shape, finite gradient or reload check fails, stop and preserve logs for diagnosis. Do not bypass a check or substitute the smoke checkpoint.
- An otherwise idle 16 GB GPU is a reasonable starting point. Runtime and peak memory remain unverified. Record actual times and peak GPU memory.

## 6. Return to Member A

Require `artifacts/scout/stage2/reload.json` and a completed epoch 60 in history.json. From scout-run execute the following.

```bash
sha256sum artifacts/scout/stage2/best_visual.pt > logs/best_visual.sha256
tar -czf ../clipreid-result.tar.gz logs artifacts/scout/stage1/history.jsonl artifacts/scout/stage2/history.json artifacts/scout/stage2/reload.json artifacts/scout/stage2/best_visual.pt configs/models.yaml
sha256sum ../clipreid-result.tar.gz
```

Return this private result archive and its checksum through the approved project channel. Retain latest.pt and features.pt privately for recovery. Include the actual machine, elapsed time, batch sizes, any interruptions and the selected epoch. Do not include dataset images, credentials or the entire training environment.

| Validation metric | Frozen E1 | Tuned E2 |
|---|---:|---:|
| Rank-1 | 40.64% | Fill from reload.json |
| Rank-5 | 73.80% | Fill from reload.json |
| Rank-10 | 81.82% | Fill from reload.json |
| mAP | 25.02% | Fill from reload.json |

Multiply ratios in reload.json by 100 for percentages. These are annotated crop retrieval scores, separate from automatic identity assignment F1. The result is a project checkpoint containing a visual state dictionary under `visual`. It cannot replace ViT-B-16.pt directly. Member A must register a distinct encoder version, verify preprocessing and reload, regenerate embeddings and evaluate a separate run. Never mix frozen and tuned vectors in one gallery. Keep the baseline available even if the tuned model wins.
