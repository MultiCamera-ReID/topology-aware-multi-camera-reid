# ProjectDemo1 Faculty Demonstration Plan

**Project:** Topology-Aware Multi-Camera Person Re-Identification System  
**Branch:** `ProjectDemo1`  
**Purpose:** Prepare a small, honest proof of pretrained OSNet cross-camera appearance matching for the faculty demonstration.  
**Dataset available:** One 11-second CAM_01 video and one 8-second CAM_02 video.  
**Status:** Temporary proof of concept; not the completed V1 pipeline.

## 1. Goal for tomorrow

Demonstrate that the two short videos can be used to extract person crops, compute pretrained OSNet embeddings, compare crops between cameras, and display the highest-similarity candidate pairs.

The demo should answer:

> Given a person crop selected from CAM_01, which person crops from CAM_02 look most similar according to the pretrained OSNet embedding model?

The result is a **ranked appearance-similarity demonstration**, not a guaranteed identity decision. Similar-looking people may be confused, and OSNet performance on this small local sample is not a formal accuracy result.

## 2. Repository findings that determine the demo scope

The current repository is a foundation skeleton, not an implemented video pipeline:

- `scripts/processing/run_pipeline.py` is a placeholder that exits with a message saying pipeline processing is not implemented.
- `app/detection/`, `app/tracking/`, and `app/reid/` contain package placeholders, not working model adapters.
- The implemented API surface is the health endpoint; observation ingestion, vector search, identity assignment, and the functional UI are not implemented.
- `data/` currently contains its README only; the two videos must be placed locally.
- The locked plan uses pretrained OSNet for the initial baseline and keeps model weights and video data out of Git.

Therefore, this branch should build only the smallest isolated demo needed for the faculty presentation. Do not imply the complete V1 backend or full pipeline is operational.

## 3. Demo scope

### Included

- Two local recorded videos: CAM_01 (11 seconds) and CAM_02 (8 seconds).
- A small set of manually selected person crops from each video.
- Pretrained OSNet inference with fixed documented preprocessing.
- L2-normalized embeddings and cosine-similarity ranking.
- A side-by-side or ranked result showing query crop, candidate crop, camera labels, and score.
- A short explanation of limitations and next steps.

### Not included

- Fine-tuning OSNet.
- Claims of validated identity recognition or generalization.
- Full YOLO + ByteTrack + tracklet processing unless already working and verified.
- PostgreSQL, pgvector, FastAPI ingestion, global identity persistence, or topology reasoning.
- A production-ready UI or complete V1 implementation.

## 4. Input data and local layout

Copy the two videos into the ignored local data directory. Do not commit the video files.

```text
data/
└── raw/
    └── projectdemo1/
        └── session_001/
            ├── CAM_01.mp4
            └── CAM_02.mp4
```

Use anonymous ground-truth labels for demonstration notes only. Do not include real names or identifying personal information in tracked files or screenshots.

For this demo, maintain a local crop manifest such as:

```csv
crop_id,camera_id,video_file,frame_number,person_label,crop_path,split
Q001,CAM_01,CAM_01.mp4,42,P001,local-crops/CAM_01/Q001.jpg,query
G001,CAM_02,CAM_02.mp4,37,P001,local-crops/CAM_02/G001.jpg,gallery
G002,CAM_02,CAM_02.mp4,91,P002,local-crops/CAM_02/G002.jpg,gallery
```

Keep the manifest local if it contains private participant correspondence. A sanitized example schema may be committed, but not participant-identifying labels.

## 5. Crop preparation

### Recommended reliable path for tomorrow

Manually select and crop a small set of clear person images from the videos. This isolates the Re-ID demonstration from detector and tracker implementation that does not yet exist in the repository.

Prepare:

- one query crop from CAM_01 for the person to search;
- two to five candidate crops from CAM_02, including the matching person if visible and at least one visually different person when available;
- preferably two or three frames per visible person, sampled at different points in the clip.

Crop the full visible person where possible, including head, torso, and legs. Avoid crops that cut off most of the body, contain multiple people, or are mostly background. Use the same crop convention for query and candidates.

### Optional detector-assisted path

If a working YOLOv8 installation and checkpoint are already available, use the detector to propose person bounding boxes, then inspect and correct the selected crops manually. Do not spend the demo preparation window implementing a full detector adapter if the model setup is not already working.

Do not use ByteTrack IDs as cross-camera identities. Tracking across cameras is not part of this proof of concept.

## 6. Embedding and matching procedure

The demo script or notebook should:

1. Load the documented pretrained OSNet checkpoint once.
2. Apply the checkpoint's expected image resize, color conversion, and normalization.
3. Generate an embedding for every query and gallery crop.
4. L2-normalize each embedding.
5. Compute cosine similarity for the query against each CAM_02 gallery crop.
6. Sort candidates from highest to lowest similarity.
7. Display the ranked crops, camera labels, crop IDs, and similarity scores.
8. Preserve the raw scores; do not manually alter ranking to make the example look successful.

For normalized vectors, cosine similarity is their dot product. Scores are similarities, not calibrated probabilities. Do not label a score such as `0.82` as an 82% probability of identity.

If multiple crops are available for the same person, show the individual crop rankings. A simple average of that person's embeddings may be explored only as a clearly labelled optional comparison, not as the sole result.

## 7. Minimal implementation on this branch

Keep this work isolated from the V1 application contracts. Suggested files:

```text
scripts/demo/projectdemo1_osnet_demo.py
notebooks/03_reid/projectdemo1_similarity_demo.ipynb   # optional, only if useful
artifacts/projectdemo1/                                # local/generated; do not commit outputs containing people
```

The simplest useful implementation is a script that accepts:

- query crop directory or one query image;
- gallery crop directory;
- OSNet checkpoint path from local configuration/environment;
- output directory for a local contact sheet or ranked result file.

Do not add database tables or API endpoints for this temporary demo. If implementation time is very limited, a notebook is acceptable, but keep the preprocessing and similarity calculation in reusable functions rather than scattered cell-only logic.

Before adding a dependency, check whether the existing environment and `requirements.txt` already provide a compatible OSNet implementation. Keep model weights outside Git and document the exact checkpoint source and identifier.

## 8. Suggested preparation sequence

### Step 1: Verify the videos

- Place both files in the local layout above.
- Confirm each opens with OpenCV or a video player.
- Record duration, FPS, resolution, and frame count.
- Confirm which people appear in each camera and note approximate frame/time ranges.

### Step 2: Prepare crops

- Select one query person from CAM_01.
- Select the corresponding person, if present, from CAM_02.
- Select other visible people as negative candidates where possible.
- Save crops using anonymous crop IDs and record their source frame numbers.

### Step 3: Verify OSNet availability

- Create/activate the documented Python 3.11 environment.
- Confirm the installed PyTorch and OSNet implementation import successfully.
- Obtain the selected pretrained checkpoint using its documented source.
- Run one crop through the model and verify a finite, non-zero embedding with the expected dimension.

### Step 4: Produce ranked comparisons

- Generate embeddings for the selected query and gallery crops.
- Compute cosine similarities.
- Save the ranking and a contact sheet locally.
- Verify that repeated runs using the same checkpoint and preprocessing produce the same ranking, allowing for small device-level floating-point differences.

### Step 5: Rehearse the faculty explanation

Explain the demo in this order:

1. The two videos are separate camera views.
2. A person crop is selected in CAM_01.
3. Pretrained OSNet converts each crop into a visual feature vector; no training or fine-tuning is performed.
4. Cosine similarity ranks CAM_02 candidates by appearance.
5. The result is a baseline similarity ranking, not a guaranteed identity decision.
6. The current repository still needs the full video ingestion, detection, tracking, storage, association, and evaluation stages.

## 9. Acceptance checklist

The `ProjectDemo1` demonstration is ready when:

- [ ] Both local videos open and their basic metadata is recorded.
- [ ] At least one person is visible in both camera videos.
- [ ] Query and gallery crops are traceable to camera, source video, and frame number.
- [ ] The selected pretrained OSNet checkpoint and source are documented.
- [ ] The model successfully generates finite embeddings of the expected dimension.
- [ ] Embeddings are normalized consistently.
- [ ] Candidate crops are ranked by cosine similarity without manual score changes.
- [ ] The display shows crops, camera labels, and similarity scores.
- [ ] The demo runs from the documented command or notebook on the presentation machine.
- [ ] Video, model weights, private crops, and sensitive manifests are not committed.
- [ ] The presentation clearly states that this is a limited proof of concept, not complete V1.

## 10. Risks and fallback plan

### OSNet checkpoint or package cannot be prepared in time

Fallback to a short, clearly labelled technical demonstration of video metadata and manually selected crops, and report OSNet setup as the next implementation task. Do not substitute a different model without documenting it or present hand-picked visual similarity as OSNet output.

### Person crops are poor or the target person is not visible in both clips

Choose another person who appears in both videos, or use a detector-assisted/manual frame selection to locate them. If nobody appears in both clips, these videos cannot demonstrate cross-camera Re-ID; they can only demonstrate video input and crop preparation.

### OSNet ranks a different-looking person first

Show the actual ranking and explain the failure. Similar clothing/appearance, viewpoint, crop quality, and the small sample can confuse a pretrained baseline. Do not alter the scores or claim a correct match unsupported by the known video content.

### No time to implement a polished interface

Use a notebook or a simple contact sheet with a printed ranking. The result and its limitations matter more than adding a UI shell for this one-day demo.

## 11. Branch boundaries and return to main

`ProjectDemo1` is a temporary demonstration branch. Keep its implementation small and label demo-only code clearly.

After the presentation:

1. Record the faculty feedback and observed limitations.
2. Do not merge demo shortcuts into `main` automatically.
3. Decide which reusable parts are appropriate for the planned V1 modules and contracts.
4. Port or reimplement approved pieces through focused issues and reviewed pull requests on the normal development workflow.
5. Keep raw videos, crops, weights, and generated results out of Git.

## 12. Honest claim for the presentation

Use wording such as:

> “This branch demonstrates a first pretrained OSNet appearance-similarity experiment using crops from two short camera videos. It ranks candidate crops across cameras. It does not yet implement the complete V1 detection, tracking, storage, association, identity-history, or evaluation pipeline, and these results are not a formal performance claim.”
