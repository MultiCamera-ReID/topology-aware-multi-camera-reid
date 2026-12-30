# SCOUT 1.0 · Phase 2 loader pilot

2026-12-21 · main at b9ea843 plus local changes. Development evidence only. Both dataset and model gates remain open.

## Input checks

Read G:/SCOUT_DATASET/scout without changing source files. The SSD README specifies academic use, attribution, privacy compliance and no redistribution. Retain the extracted crops and manifests privately. The source is JPEG frames at nominal 10 FPS. Sequence 1 has 25 camera folders and 299,054 filenames. Sequence 2 has 22 and 263,373. All 47 MOT files match the downloaded annotation archive by SHA-256. This corrects the earlier count of 48. Decoded three sample frames per folder at 1920 × 1080. Full JPEG integrity remains unchecked.

Use sequence 1 calibration view IDs and sequence 2 timestamp keys without underscores. Every expected timestamp index has a frame. Sequence 1 cameras 13 and 14 contain 54 extra images in total. Sequence 2 has 253 images without matching times. Do not assume constant sampling or use unmapped frames for transition learning. Check synchronization and annotation provenance before freezing.

## Provisional development protocol

Use sequence 1 cameras 0–7 only. From 2,347,972 MOT rows, retain every fifth frame and fully contained boxes at least 20 × 64 pixels. This gives 88,085 candidate boxes from 629 IDs. Require three samples in each of at least two cameras, leaving 479 IDs. These are annotation IDs. Cross-camera appearance and continuity require further review.

Use frame boundaries 7800, 9600 and 11400. Remove 78 IDs whose full first-to-last annotation span crosses a boundary. Training has 301 IDs, validation 42, test 48 and faculty 10. This temporal split reserves continuous clips. Assess coverage, repeated people with fragmented IDs, ignored regions and time-of-day bias before acceptance.

Sample three frames per eligible camera and ID at quarter, half and three-quarter positions. Export training and validation only. The 5,121 PNGs have distinct SHA-256 digests. Training has 4,560 images. Validation uses the first sample per camera and ID as query and the remaining two as gallery, giving 187 queries and 374 gallery images. Each query has another-camera positive. The project retrieval scorer excludes all same-camera candidates. Use that rule consistently for E1 and E2. The upstream default evaluator may use different exclusions.

Development CSV SHA-256 is 57e520a0f09a55b3f7cd3043b5926b549563f76a28e4f69c2ff591008e75fe1c.

## Reproduction

From the repository root with the application lock installed, replace the first argument with the actual external dataset path. Reruns replace pilot outputs under artifacts/scout.

```text
python scripts/data/audit_scout.py G:/SCOUT_DATASET/scout
python scripts/data/scout_pilot.py G:/SCOUT_DATASET/scout
python -m pytest tests/unit -q
```

In the training environment from [Phase 0](scout_foundation_and_evaluation.md), use a private copy of development.csv and pilot_crops under artifacts/scout. No SSD is needed for this loader check.

```text
git clone https://github.com/Syliz517/CLIP-ReID.git artifacts/clip_reference
git -C artifacts/clip_reference checkout eb1898b72c882875f478bebfc6d41644eece0a5d
python scripts/training/check_loaders.py
```

Verified on this laptop using CPU PyTorch 2.2.2, torchvision 0.17.2 and an isolated package directory containing timm 1.0.15, safetensors 0.5.3 and huggingface-hub 0.29.3. All three loaders yielded a finite 16 × 3 × 256 × 128 batch. Stage 2 had four samples for each of four IDs. No model forward pass was performed.

## Frozen development protocol and results

The source is synchronized. Preserve shared frame indices and retain actual capture times for later travel-time modelling. The verification command below compared all 62,022 selected boxes with raw projections, including track, camera and frame. No boxes were missing or mismatched and no selected ID crossed a time boundary in cameras 0–7. Spot checks of two training tracks across all eight views showed consistent clothing and framing. This does not rule out fragmented identities. Freeze development.csv at the digest above for paired model comparisons. Test and faculty metadata participated only in split integrity checks.

```text
python scripts/data/verify_scout.py G:/SCOUT_DATASET/scout
python scripts/training/check_loaders.py --frozen-weights models/ViT-B-16.pt
python scripts/training/learn_prompts.py
```

Pinned ViT-B/16 SHA-256 5806e77cd80f8b59890b7e101eabd078d9fb84e6937f9e85e4ecb61988df416f verified against the upstream model URL. See the [OpenAI CLIP license](https://github.com/openai/CLIP/blob/main/LICENSE) and [model card](https://github.com/openai/CLIP/blob/main/model-card.md). Keep the study offline for academic benchmarking and closed faculty review. No surveillance deployment, face recognition or public release of data or weights.

Reference preprocessing uses RGB at 256 × 128, mean and standard deviation 0.5 per channel, a 16 × 8 patch grid and concatenated 768 + 512 class features normalized to unit length. This is the frozen reference with CLIP-ReID preprocessing. Across 187 validation queries and 374 gallery crops, excluding same-camera candidates, Rank-1 was 40.64%, Rank-5 73.80%, Rank-10 81.82% and mAP 25.02%. Private outputs are pilot_frozen.json and frozen_rankings.json.

CPU Stage 1 smoke test used four training images from four labels. Eight Adam updates reduced symmetric contrastive loss from 4.07654 to 0.11442. A second process restored epoch 8 and the saved prompt tensor exactly. Full prompt learning and validation on the college GPU remain pending. See [college run instructions](college_gpu_prompt_training.md).
