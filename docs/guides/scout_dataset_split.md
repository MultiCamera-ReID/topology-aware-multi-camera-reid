# PersonReId V2 SCOUT data plan

Use **Sequence 1 for development, CLIP-ReID training and the held-out crop test**. Use **Sequence 2 for the end-to-end showcase, performance measurements and a separately reviewed accuracy evaluation**. This is the project protocol for the local SCOUT 1.0 release.

## Local readiness

Checked on 28 December 2026 for the [January 4 handover plan](../architecture/archive_platform_implementation_plan.md#delivery-around-the-january-4-archive-handover). No external drive is required through the M16 local candidate.

| Local input | Verified evidence | Boundary |
|---|---|---|
| Sequence 1 MP4s under `C:\Users\fayas\SCOUT_sequence_1_MP4` | ffprobe reported 1920 × 1080, 10 fps and 1,196 seconds per camera for IDs 0–7. Together they provide 2 h 39 min 28 s of video. | Metadata checks do not prove frame alignment or indexed coverage. Check Coverage before timing a search. |
| Primary training and validation | SHA-256 matched the manifests for all 17,851 training crops from 301 IDs and 561 validation crops from 42 IDs. The pilot ZIP and base weights are present. | Prepare tooling locally. Recheck identity separation and model fingerprints before training in M17a. |
| Held-out Sequence 1 | 696 manifest rows across 48 IDs reference 538 available JPEG paths. | Only path existence was checked. Keep these images out of development, tuning and checkpoint selection. |
| Sequence 2 | The local timestamp inventory lists 22 timed IDs. | Inspect actual recordings on arrival. Fixtures can test paging and selection only. |

## What the local release contains

| Local source | Sequence 1 | Sequence 2 | Project use |
|---|---:|---:|---|
| MOT 2D annotations | 25 cameras, 4,878,467 rows | 22 cameras, 3,349,724 rows | Camera, zero-based original frame, track ID and bounding box |
| Raw annotations | 25 projected cameras, 2,562 track IDs | 22 projected cameras, 6,288 track IDs | Identity spans across views, projection checks and reference trajectories |
| Timestamp maps | 25 cameras, frames 0–11959 | 22 cameras, frames 0–11959 | Align camera footage and evidence on a common timeline |
| COCO image records | 22 cameras, 66,138 records | 11 cameras, 38,749 records | Optional format and spot checks. Use MOT and raw for the coverage inventory. |
| Loose local JPEGs | All 11,960 frames each for cameras 0–7 | 1,200 frames each for cameras 0, 2, 5, 6, 7, 8, 9 and 10 | Existing development and short rehearsal data |

Sequence 2's timed and labelled roster is **cam_0, cam_2 and cam_5 through cam_24**. The local release omits **cam_1, cam_3 and cam_4** from both the timestamp map and the raw and MOT camera rosters. The supported full showcase target is **22 cameras**, pending a check of the external drive at handover. Each timed camera spans about **19 minutes 56 seconds**, or about **7.31 camera-hours** across all 22. A timestamp roster alone does not verify the presence or integrity of every JPEG.

Use the camera-device mapping from calibration for Sequence 1 timestamps and the `camN` keys for Sequence 2. Preserve original frame indices and capture times in a conversion manifest with the MP4 offset and missing-frame handling. The actual capture times contain irregular intervals. The Sequence 2 raw timeline has frames beyond the timestamp map, and 11 MOT files contain a labelled frame 11960. Exclude untimed frames from timed playback and scoring until a verified time mapping exists. Keep the original annotations intact.

Treat an annotation identity as **sequence plus track ID**. There are 1,989 equal numeric IDs in the two raw files. The local preservation guide scopes them by sequence, so numeric equality gives us no verified mapping between recordings. Report Sequence 2 as a separate-sequence evaluation. An unseen-person claim across sequences requires a verified cross-sequence identity mapping or a separate dataset with independently established identities.

## Sequence 1 partitions

Keep the existing experimental split and checkpoint-selection protocol. The earlier 70/15/15 suggestion was provisional. Assign a person to one partition across all cameras. Rechecking the selected identities against the complete raw annotation spans preserved all four existing groups.

| Role | Source frame interval | Annotation IDs | Exact input |
|---|---|---:|---|
| M17a pilot | 0–7799 | 301 | 4,560 crops in the existing GPU package for pipeline checks |
| M17a primary training | 0–7799 | 301 | 17,851 eligible crops from cameras 0–7 in the filtered archives |
| M17a validation | 7800–9599 | 42 | 187 queries and 374 gallery crops from cameras 0–7. Choose checkpoints and thresholds here. |
| M17b held-out ReID test | 9600–11399 | 48 | 232 queries and 464 gallery crops to extract from 538 original JPEGs already local, about 270 MiB of source frames. |
| Closed faculty fallback | 11400–11959 | 10 | 87 reserved crops from 76 original JPEGs already local, about 41 MiB. Keep the fallback outside training, validation and scoring. |

Follow the [V2 fine-tuning guide](scout_clipreid_training_plan.md) to prepare the primary training package separately from the pilot. Both use the same 301 IDs. The current frozen baseline and tuned model use the same test query/gallery manifest, with same-camera entries excluded for each query. Compare Rank-1, Rank-5 and mAP. Open the labelled test crops after freezing the checkpoint, thresholds and evaluation protocol. Sequence 1 whole-camera MP4s have already been used for application development. Record that prior footage exposure and describe the resulting test as the **held-out labelled crop test within this site**.

**Optional expanded training experiment.** The existing filtered lossless crop archives contain 51,286 training candidates from 1,127 IDs and 25 cameras, about 1.09 GiB of archive files. All filtered IDs remain before frame 7800 across the full raw annotation spans. Run this as a separate experiment with the same validation and test protocol. Compare it with the primary experiment before adopting it. The [EPFL release notes](https://scout.epfl.ch/) identify full annotations for the first eight cameras of Sequence 1 and automatically produced labels for the remaining cameras. File presence and box agreement do not establish manual label verification. Retain the sources of candidate labels and review a sample before using the expanded pool.

## Sequence 2 partitions

| Role | Range and cameras | Inputs and evaluation |
|---|---|---|
| R7 archive, playback and performance | Full timed frames 0–11959 for the 22 verified camera IDs | Read one camera at a time from the external drive or a verified backup. Keep synchronized MP4s locally with the conversion manifest, camera roster and timestamps. Measure indexing time, derived storage, coverage, warm search latency and zero new processing jobs per warm search. |
| R7 rehearsal and academic showcase | Use frames 10500–11959 for planned showcase examples | The existing eight-camera clips cover 10500–11699 and can rehearse the workflow. Use the full synchronized MP4s for the full showcase. |
| M17b separate-sequence crop evaluation | Candidate frames 0–10499 across the 22 cameras | The local weak-reference manifest contains 114,244 crops from 3,555 annotation IDs. It excludes two IDs with raw occurrences in the showcase interval. Reuse the pre-extracted lossless archives if this evaluation is run. Report weak-label scores separately. |
| M17b end-to-end accuracy evaluation | Pre-register independently checked cases within frames 0–10499 | Use MP4s, time mapping, annotations and a reviewed case sheet recording expected cameras and sightings, including negative cases. Use calibration or a verified camera map for topology scoring. Freeze the prompts, cases and scoring rules before inspecting accuracy results. Report person retrieval and journey results separately from operational metrics and any weak-label benchmark. |

Training and model selection use the Sequence 1 partitions. Sequence 2 landmark annotations, boxes and IDs can support human scoring. Their presence does not establish verification quality. Keep the complete JPG archive on the external drive with a backup. Stage individual cameras only as needed for conversion and timing checks.

## What to have ready at each stage

1. **Full R7 after handover:** Read the 22 expected Sequence 2 camera folders one at a time for conversion, or provide verified synchronized MP4s with a frame-to-time manifest. The annotations, timestamp maps and calibrations are already local. Keep the successfully checked MP4s and conversion manifest.
2. **M16:** Use local Sequence 1 and disposable copies for installation, indexing resumption, source-loss and recovery. Use synthetic or disposable inputs for deletion and replacement. Reuse the verified full R7 archive for final sign-off after the drive arrives.
3. **M17a:** Prepare the 17,851-crop training package from local filtered archives with the existing validation set and pinned base model. Keep checkpoints, crops and labels outside Git.
4. **M17b:** Use the local Sequence 1 held-out JPEGs selected by the manifest and the registered Sequence 2 archive with reviewed accuracy cases. Verify saved queries and cross-camera positives before scoring. Keep SCOUT material in authorized academic storage. For product or deployment evaluation, use separately authorized camera archives.

## Local audit outputs

The ignored `artifacts/scout-partitions/` directory contains the inventory summaries, camera scope CSV, crop manifests and `SHA256SUMS`. Train and validation crop paths resolve relative to `artifacts/scout/`. Held-out and faculty frame paths resolve relative to `SCOUT_local/`. Expanded and Sequence 2 crop manifests resolve archive names relative to `SCOUT_local/preservation/` and crop paths inside those ZIPs.

The audit read both raw annotation files, all 47 MOT files and both COCO image inventories. The original pilot check matched all 62,022 selected boxes to raw projections. All 538 selected test JPEGs and 76 reserved faculty JPEGs match their preserved checksums. The source-frame checksum inventory has no identical file digest shared between the Sequence 1 partitions. SHA-256 integrity checks establish exact-byte matches. Label fragmentation, human label quality and identity overlap across recordings require separate review.
