# College GPU run · Stage 1 only

Use private Linux or WSL2 x86-64 storage and Python 3.11 with Git, NVIDIA drivers and package download access. The development kit contains restricted SCOUT crops for personal academic use on an authorized machine. Do not publish or share it. Extract into an empty folder. Retain the SCOUT attribution and terms in SCOUT_README.md.

```bash
unzip scout-stage1.zip -d scout-stage1
cd scout-stage1
nvidia-smi
python3.11 -m venv .venv-training
source .venv-training/bin/activate
python -m pip install -r requirements-training.lock
python -m pip check
git clone artifacts/clip_reference.bundle artifacts/clip_reference
python scripts/setup/check_training.py
python scripts/training/check_loaders.py
python scripts/training/learn_prompts.py
python scripts/training/learn_prompts.py --train --batch 16
```

Stop on any failed check. For 8 GiB GPUs start with --batch 8. Use the same batch size to resume after interruption. The training output goes to artifacts/scout/stage1. Preserve the complete directory including history.jsonl, latest.pt and features.pt on private persistent storage. Move a previous run directory aside before changing batch size. Run the same training command again to restore the last completed epoch. The four-image smoke checkpoint lives separately and must never initialize Stage 2.

The trainer uses full precision, frozen CLIP encoders and four learned tokens per training ID. The default schedule uses Adam, five warmup epochs and cosine decay through epoch 120. Batch 16 is a smaller experimental setting than the reference batch 64. Keep the manifest, batch, dependency versions and peak VRAM in the experiment record. Confirm epoch 120, finite losses, successful reload and prompt shape [301, 4, 512] before Stage 2. The checkpoint stores prompt_learner.cls_ctx and optimizer state. A later Stage 2 loader must import that tensor into the matching identity map. It is not a full model checkpoint.

Estimated hardware for this pilot is one 8 GiB NVIDIA GPU with reduced batches, 16 GiB host RAM and 30 GiB free storage. Prefer 12–16 GiB VRAM and 32 GiB RAM. Validate on hardware before adopting a batch size. Leave memory headroom and stop if another process competes for the card.
