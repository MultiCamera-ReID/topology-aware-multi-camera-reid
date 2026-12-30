# Fine-tuning CLIP-ReID for PersonReId V2

**Decision for M17** — Start from the pretrained OpenAI CLIP ViT-B/16 weights. Fine-tune the appearance encoder using **17,851 Sequence 1 crops of 301 annotated identities from cameras 0–7**. Use the existing 42-ID validation set to choose a checkpoint. Compare the selected model with the frozen encoder on 48 held-out IDs. Use Sequence 2 to check how the complete application performs.

The data is already local for the primary fine-tuning experiment. The existing GPU ZIP trains on **4,560 crops**. Preparing a separate 17,851-crop package is the first implementation task for M17a. Full fine-tuning and final scoring are pending.

## 1. What we want to improve

An operator finds a person on Camera 0, locks that observation, and looks for the same person on Camera 6. The appearance encoder turns each person crop into a vector. We want observations of the same person across cameras to rank above similar-looking people. Lighting, viewing angle, distance, occlusion and clothing similarity make this difficult.

The project uses the [two-stage CLIP-ReID method](https://arxiv.org/abs/2211.13977). It learns identity-specific prompts and then adapts the visual encoder. At inference the application compares visual embeddings for people it may never have seen during training. The training ID labels are internal to the experiment.

The separate semantic encoder handles text descriptions such as “a person in a red jacket.” Detection, tracking, camera timing and topology also affect the final journey. Measure each of these outcomes separately. A gain in crop retrieval alone establishes an improvement in appearance matching.

## 2. Final dataset division

Frame numbers below are original, zero-based and inclusive. An ID count refers to an annotation label. Each experiment starts from the same base weights. Training variants share source data, so run them independently.

| Stage or experiment | Data | IDs | Samples | Purpose |
|---|---|---:|---:|---|
| R7 | Sequence 2, timed frames 0–11959, 22 cameras | — | About 7.31 camera-hours | Base-model showcase, indexing, playback, latency and storage measurements |
| M16 local candidate | Sequence 1 cameras 0–7 and disposable copies | — | As needed | Installation, restart, retention and replacement tests. Prepare evaluation scripts with fixtures and keep the base model active. |
| M16 full-site sign-off | Verified R7 Sequence 2 archive after the [drive handover](../architecture/archive_platform_implementation_plan.md#when-the-drive-is-available) | — | Confirm roster on arrival | Repeat operational checks and fix regressions before M17a. Keep held-out accuracy cases sealed. |
| M17a frozen baseline | Sequence 1 validation, cameras 0–7 | 42 | 187 queries + 374 gallery images | Measure the pretrained encoder before adaptation |
| M17a pilot | Sequence 1, frames 0–7799, cameras 0–7 | 301 | 4,560 crops | Existing reproducible package for pipeline checks or a smaller comparison run |
| **M17a primary training** | **Sequence 1, frames 0–7799, cameras 0–7** | **301** | **17,851 crops** | More samples per identity and camera under the existing split |
| M17a optional expanded training | Sequence 1, frames 0–7799, cameras 0–24 | 1,127 | 51,286 candidates before further quality review | Test whether additional identities and camera views help |
| M17a validation for every run | Sequence 1, frames 7800–9599, cameras 0–7 | 42 | 561 crops | Checkpoint selection, model comparison and threshold development |
| M17b primary test | Sequence 1, frames 9600–11399, cameras 0–7 | 48 | 232 queries + 464 gallery images from 538 JPEGs | Frozen versus selected model after all choices are locked |
| Closed faculty fallback | Sequence 1, frames 11400–11959 | 10 | 87 reserved crop coordinates from 76 JPEGs | Reserve for demonstration only |
| M17b optional separate-sequence test | Sequence 2, candidate frames 0–10499 | 3,555 | 114,244 crops | Secondary benchmark with potentially noisy labels |
| M17b system accuracy | Sequence 2, preselected cases in frames 0–10499 | Record reviewed count | Independently reviewed sightings and journeys | Person lock, false matches, route recovery and topology impact |
| Planned showcase examples | Sequence 2, frames 10500–11959 | — | Timed video | Rehearse on this interval to protect the accuracy cases |

The frozen baseline and validation rows refer to the **same 561 crops**. The 301 training IDs, 42 validation IDs, 48 test IDs and 10 reserved IDs form the original 401-ID pilot partition. The expanded experiment adds training identities while retaining the same validation and test identities. The pilot, primary and expanded crop counts must never be summed as unique training samples.

**Why choose 17,851?** All 301 pilot identities remain represented in at least two eligible cameras. The primary set gives about 59 crops per identity on average, compared with 15 in the pilot. Additional nearby frames can be visually similar. The larger sample count gives us an experiment to run, with improvement to be demonstrated on validation. The [SCOUT release notes](https://scout.epfl.ch/) identify complete annotation coverage for the first eight cameras in Sequence 1 and noisy automatic labels elsewhere. Start with those eight, and treat the 25-camera experiment as optional.

## 3. Where the inputs live

On this workstation the dataset root is `C:\Users\fayas\SCOUT_local`. The paths below are relative to that root unless marked “repo.” Keep private training data, generated manifests and weights outside version control.

| Input | Location and use |
|---|---|
| Original annotations | `annotations/mot_format/sequence_1/cam_*.txt` supplies frame, ID and box. Use `annotations/raw/annotations_sequence_1_raw.json` for whole-identity spans and projection checks. |
| Camera timing | `timestamps/` and `calibrations/` provide per-camera timestamps and device mapping. Retain these for provenance and system scoring. |
| Existing pilot | `preservation/gpu-kit/scout-gpu.zip` contains the pilot train and validation archives, base weights, runner and checksums. The [pilot walkthrough](clipreid_gpu_walkthrough.md) applies to that package. |
| Primary and expanded training | `preservation/train_candidates.filtered.csv` and `preservation/train_candidates/cam_N.zip`. Resolve the CSV's `archive` field against `preservation/` and its `path` inside that ZIP. |
| Validation | Repo `artifacts/scout/development.csv` rows with `split=validation`. Resolve paths against repo `artifacts/scout/`. The pilot's existing validation PNGs stay fixed. |
| Held-out and fallback | Repo `artifacts/scout-partitions/sequence_1_heldout.csv` and `sequence_1_faculty.csv` in that directory. Resolve JPEG paths against the dataset root. The CSVs hold coordinates for later extraction. |
| Sequence 2 | Repo `artifacts/scout-partitions/sequence_2_camera_scope.csv` and `sequence_2_weak_reference.csv`. The latter points into `preservation/evaluation_only/`. The synchronized MP4s are for the full application. |
| Base encoder | Repo `models/ViT-B-16.pt`, matching `configs/models.yaml`, and the pinned upstream checkout in `artifacts/clip_reference/`. |

The private CSVs in `artifacts/` are local audit outputs. Back them up with their checksums before moving to a GPU host. A fresh Git checkout contains the code and docs. Only the training and validation inputs belong in the training bundle. Leave test and showcase material on the evaluation machine.

## 4. Build the primary training selection

### Reproduce the crop selection

The preserved training candidates were selected from every fifth source frame. The original policy required a valid timestamp, a box fully inside 1920 × 1080, width of at least 20 pixels and height of at least 64 pixels. It excluded IDs observed at or after frame 7800 across all cameras. It sampled up to 12 crops per eligible camera and ID. The filtered list removes exact duplicate crop hashes and known shared hashes with the preserved Sequence 2 pool. See [candidate planning](../../scripts/data/expanded_plan.py) and [duplicate filtering](../../scripts/data/expanded_filter.py).

Use the existing filtered CSV as the input. Restrict to cameras 0–7 and repeat the minimum-view check **after** restricting cameras. This reduces 17,875 rows to 17,851. The following read-only Python check runs from the repository root. It verifies the selected PNG bytes directly inside the ZIPs.

```python
import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

preserved = Path(r"C:\Users\fayas\SCOUT_local\preservation")
source = preserved / "train_candidates.filtered.csv"
assert hashlib.sha256(source.read_bytes()).hexdigest() == (
    "6101d7472bcb63deb73015753932290cf4bb8e3703053c4d8620b582bb0fc523"
)
with source.open(newline="", encoding="utf-8") as stream:
    rows = [
        row for row in csv.DictReader(stream)
        if row["sequence"] == "sequence_1" and 0 <= int(row["camera"]) < 8
    ]
assert len(rows) == 17_875
assert all(0 <= int(row["frame"]) < 7800 for row in rows)
counts = Counter((row["pid"], row["camera"]) for row in rows)
views = Counter(pid for (pid, camera), count in counts.items() if count >= 3)
primary = [
    row for row in rows
    if counts[row["pid"], row["camera"]] >= 3 and views[row["pid"]] >= 2
]
ids = {row["pid"] for row in primary}
assert (len(primary), len(ids)) == (17_851, 301)
assert len({row["sha256"] for row in primary}) == len(primary)
with Path("artifacts/scout/development.csv").open(newline="") as stream:
    pilot = list(csv.DictReader(stream))
assert ids == {row["pid"] for row in pilot if row["split"] == "train"}
validation = [row for row in pilot if row["split"] == "validation"]
assert len(validation) == 561
assert ids.isdisjoint(row["pid"] for row in validation)
assert {row["sha256"] for row in primary}.isdisjoint(
    row["sha256"] for row in validation
)
by_archive = defaultdict(list)
for row in primary:
    by_archive[row["archive"]].append(row)
for archive, members in by_archive.items():
    with ZipFile(preserved / archive) as crops:
        for row in members:
            assert hashlib.sha256(crops.read(row["path"])).hexdigest() == row["sha256"]
print(Counter(row["camera"] for row in primary))
```

| Camera | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Primary training crops | 2,340 | 2,321 | 2,292 | 2,069 | 2,061 | 1,964 | 2,446 | 2,358 |

The pilot and primary lists share **436 person-camera-frame combinations**. Build the primary dataset directly from the filtered archives. Appending pilot crops would overrepresent those observations. Use the original PNGs to avoid a second round of video compression.

### Prepare the private run directory

1. Start with a clean experiment directory for each model, using the repository layout expected by the training scripts. Preserve the existing pilot directory, baseline and smoke-test artifacts.
2. Extract only the selected training members to unique relative paths beneath that run's `artifacts/scout/`. Copy the same 561 validation PNGs. Verify each extracted crop against its manifest digest and decode it as RGB. Keep a separate provenance CSV with sequence, original camera, frame, timestamp, bounding box, source hash and crop hash.
3. Write the run's `development.csv` with columns `split,pid,camera,frame,path,sha256`. Use the values `train` and `validation`. Expect **18,412 rows** in the primary run. The loader reads ordinary image files. ZIP member names alone cannot serve as extracted paths.
4. Keep original PIDs in the CSV. The [dataset adapter](../../app/datasets/scout.py) maps sorted training PIDs to contiguous labels 0–300. Save that map with the run. Ensure the 301 training IDs are disjoint from validation, held-out and faculty IDs. Recheck raw spans if any selection changes.
5. Review a sample of crops per camera for incorrect identities, occlusions, excessive background and tiny subjects. The pilot median height was 108 pixels. Resizing enlarges those pixels but cannot recover missing detail. Log exclusions, repeat the minimum-view check and version any revised manifest.
6. For optional expanded training use the 25-camera filtered pool as a new input. Audit pseudo-labels across cameras, especially similar clothing and fragmented tracks. Record retained counts and label quality. Repeat all overlap checks and remap classes for that run. Use the same validation data.

## 5. What must change before the GPU run

The existing scripts implement the two learning stages. The primary data package still needs preparation. These are the concrete compatibility checks for M17a.

| Component | Current behavior | Required action |
|---|---|---|
| [Package builder](../../scripts/training/package_scout.py) | Checks the original pilot, including 4,560 training crops | Add a separate manifest-driven build for the primary and expanded runs. Validate the chosen counts, IDs and hashes. Preserve the pilot build. |
| [Baseline and loaders](../../scripts/training/check_loaders.py) | Saves the digest of the complete development manifest with the frozen score | Recompute the baseline in each new run, even with identical validation images. Stage 1 checks this digest. |
| [Stage 1](../../scripts/training/learn_prompts.py) | Creates a prompt table using the number of training IDs | Use a clean cache and fresh prompt parameters for each training manifest. |
| [Stage 2](../../scripts/training/finetune_image_encoder.py) | Checks a 301 × 4 × 512 prompt tensor, 187 queries and 374 gallery images. Uses repo-relative paths. | Primary dimensions fit. For expanded training, derive the class count from the reviewed manifest and validate the label map and checkpoint dimensions. Keep the fixed validation checks. |
| [GPU launcher](../../scripts/training/scout_gpu.sh) | Checks for 187 queries, 301 classes and 8 cameras | Keep this for the pilot and primary. Parameterize the expanded run and regenerate package checksums. The launcher expects a matching baseline to be packaged ahead of training. |
| Held-out scoring | The development loader accepts training and validation rows | Prepare an evaluation-only loader for the held-out manifest. It must preserve query and gallery roles and exclude same-camera comparisons. |

Do not reuse prompt caches, optimizer states or latest checkpoints between different manifests. Run all commands against the matching experiment copy. The ready-made pilot ZIP remains useful for testing the GPU environment before rebuilding the larger package.

## 6. Run the two training stages

Use a Linux x86-64 host with Python 3.11, an NVIDIA CUDA GPU, persistent storage, the pinned upstream revision and [training dependencies](../../requirements-training.lock). Start with a batch of 16. Batch 8 is the supported fallback if memory is constrained. The existing guide suggests a 16 GiB GPU as a starting point. Record measured peak memory and elapsed time. The full schedule requires CUDA.

### Establish the frozen reference

After preparing the isolated experiment tree and activating its training environment, run these commands from its repository root. Use a fresh directory if changing batch size. The first three commands check the environment and the data path. The final two commands start full training.

```bash
python scripts/setup/check_training.py
python scripts/training/check_loaders.py --frozen-weights models/ViT-B-16.pt
python scripts/training/learn_prompts.py
python scripts/training/learn_prompts.py --train --batch 16
python scripts/training/finetune_image_encoder.py --train --batch 16
```

The Stage 1 command without `--train` is a four-image smoke test using its own output folder. The full run starts independently. Check the number of classes, query/gallery sizes, finite tensors and the frozen baseline before spending GPU time.

### Stage 1 — Learn a description for each identity

Freeze both CLIP encoders. Resize each training crop to 256 × 128, convert to RGB tensors and normalize each channel with mean 0.5 and standard deviation 0.5. Cache the projected image features once. Give each identity four learnable 512-dimensional tokens in the template `A photo of a X X X X person.`

For example, images labelled with the same PID on Cameras 0 and 6 share a prompt. The loss rewards matching the images to their own prompt in both directions. Multiple examples of the same ID in a batch count as positives. Human-written captions are unnecessary.

- Optimize only the prompt tokens with Adam for **120 epochs**, weight decay 0.0001. Warm up for five epochs from a nominal 0.00001 toward 0.00035, then follow the code's cosine schedule to 0.000001.
- Keep the seed policy of 42 and deterministic epoch shuffles. Inspect loss and finite gradients. Save `stage1/features.pt`, `stage1/latest.pt` and `stage1/history.jsonl` under the run's `artifacts/scout/`.
- Verify a completed epoch 120, consistent model and manifest metadata, the correct label map, finite learned tokens and successful reload before Stage 2.

### Stage 2 — Fine-tune the visual encoder

Encode the learned prompts once to form a fixed text vector per training identity. Update the visual encoder and two training classification heads. The current loader uses four examples per identity, giving four identities at batch 16 or two at batch 8. Augmentation includes horizontal flips, padding, random cropping and random erasing. Validation uses deterministic resizing and normalization.

| Loss | What it teaches | Current setting |
|---|---|---|
| Identity classification | Distinguish the training IDs using the 768- and 512-dimensional outputs | Weight 0.25 on the sum, label smoothing 0.1 |
| Triplet | Bring the hardest matching example closer than the closest different identity | Margin 0.3, summed across three feature outputs |
| Image-to-text classification | Align the projected visual embedding with its learned identity description | Weight 1, label smoothing 0.1 |

Run **60 epochs** with Adam, weight decay 0.0001 and peak learning rate 0.000005. Warm up over ten epochs and reduce the rate by a factor of ten after epochs 30 and 50. Clip the gradient norm at 1.0. The script evaluates every five epochs and keeps the first checkpoint achieving the highest validation mAP. It saves optimizer and model state after each completed epoch.

The exported appearance descriptor concatenates the 768- and 512-dimensional visual outputs and normalizes the resulting **1,280-dimensional vector**. This matches the archive appearance interface.

## 7. Choose the checkpoint and run the final test

The stored frozen baseline comes from the pilot validation set. Reproduce it on the same validation images before comparing runs. Fill the table from actual reload reports. Blank results are pending.

| Validation run | Rank-1 | Rank-5 | Rank-10 | mAP |
|---|---:|---:|---:|---:|
| Existing frozen ViT-B/16 | 40.64% | 73.80% | 81.82% | 25.02% |
| Pilot fine-tune, if run | — | — | — | — |
| Primary fine-tune | — | — | — | — |
| Expanded fine-tune, if run | — | — | — | — |

**Query** means the example of the person we want to find. **Gallery** means the pool of possible matches. For each validation person and camera, the earliest of three selected crops is the query and the other two join the gallery. Exclude every gallery image from the query camera. Each query must have a positive in a different camera. Apply the same rules to the held-out query and gallery lists.

Rank-1 is the fraction of queries whose first eligible result has the correct ID. Rank-5 and Rank-10 allow a correct match in the first five or ten results. Mean average precision (mAP) rewards ranking all relevant images early. The [project scorer](../../app/reid/metrics.py) returns ratios. Multiply by 100 when reporting percentages.

1. Select the candidate by validation mAP. Inspect Rank-1, false matches, camera-pair breakdowns and the performance of small or partly occluded subjects. Prefer the simpler run in a tie. Set operational thresholds using development cases.
2. Reload `stage2/best_visual.pt` and confirm validation mAP agrees within 0.00001. Record the checkpoint digest, epoch, configuration, model fingerprint, manifests, seed, hardware, elapsed time and peak GPU memory. Preserve `stage2/history.json`, `stage2/reload.json` and the two training histories.
3. Freeze the chosen model, scoring rules, thresholds and topology revision. Extract held-out crops from their original JPEGs using the manifest's `x, y, w, h` coordinates. Crop from `(x, y)` to `(x + w, y + h)`, save lossless PNGs and verify 232 queries and 464 gallery crops.
4. Score the frozen and selected encoders on the identical held-out inputs. Report both scores, differences in percentage points and failures. Estimate uncertainty by resampling whole test identities together, since queries for one person are correlated. The eight-camera video has been used for development. Describe this as a held-out labelled crop test at the same site.
5. Keep the frozen encoder available if the tuned model fails to improve retrieval or causes unacceptable false matches. Document the result and reserve fresh evaluation material for future tuning cycles.

## 8. Integrate with PersonReId and verify end-to-end results

Bring the selected `best_visual.pt`, `reload.json`, exact training-run `development.csv` and checksums to the application machine. Verify the SHA-256 against the recorded run. The following PowerShell example assumes the three files are together under `artifacts/incoming/`.

```powershell
$report = Get-Content -Raw artifacts/incoming/reload.json | ConvertFrom-Json
.venv-worker/Scripts/python.exe -m scripts.processing.import_encoder artifacts/incoming/best_visual.pt --sha256 $report.sha256 --manifest artifacts/incoming/development.csv
```

The [offline importer](../../scripts/processing/import_encoder.py) checks the model configuration, manifest digest, checkpoint structure and visual parameters. It writes a versioned `visual.npz` and `model.json` under `artifacts/encoders/<model-id>/`. Record the returned model ID. Follow the [encoder handoff guide](clipreid_checkpoint_handoff.md) for additional checks.

1. Make the registered encoder available to the API and indexing workers. Configure `ARCHIVE_REID_MODEL` with that ID, restart the relevant services and verify that new work uses the expected appearance fingerprint.
2. Build appearance vectors for the selected footage under the new version. Reuse compatible tracking and semantic work. Verify coverage and recompute dependent associations and map suggestions. Compare vectors within a single model version. Keep the old index available for rollback and record the extra storage used during the transition.
3. Replay the same reviewed Sequence 2 cases with the base and tuned versions. Hold footage, time ranges, semantic search settings and manual topology constant for the model comparison. Separately compare topology-assisted and appearance-only searches.
4. Report true and false cross-camera links, missed visits, person-lock and journey quality, operator corrections, search latency, indexing time and storage. Verify warm searches queue zero video-processing jobs. Report automatically labelled results separately from manually reviewed cases.
5. Keep the selected model only after checking reload, query results, playback, journey export and rollback. Restore `ARCHIVE_REID_MODEL=base` with its matching index if needed.

## 9. Evidence and remaining limits

The local audit matched the primary CSV to the preserved filtered source, read all **17,851** selected ZIP members, verified their SHA-256 digests and confirmed the same 301 training IDs as the pilot. The selected IDs are disjoint from the labelled validation, test and faculty groups. The full 25-camera candidate pool also passed the ID boundary check. These checks establish file integrity and split membership. They cannot establish that every label depicts the correct person.

Sequence 2 uses cameras 0, 2 and 5–24 in the local timestamp roster. Preserve capture timing during conversion. Treat cross-sequence numeric ID matches as unverified until checked. Report separate-sequence results with that limitation. Use the [SCOUT data plan](scout_dataset_split.md) for timing, storage and annotation details, and the [V2 roadmap](../architecture/archive_platform_implementation_plan.md) for stage order.
