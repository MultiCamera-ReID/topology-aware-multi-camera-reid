# Phase 3 · Frozen appearance retrieval

Run from the project root. No server or optimizer is involved. SCOUT supplies validation examples only. The pinned OpenAI ViT-B/16 weights use the visual architecture in CLIP-ReID revision eb1898b72c882875f478bebfc6d41644eece0a5d. This is a frozen CLIP baseline. No Re-ID fine-tuned weights were used.

## Reproduce

Use the [verified pilot](scout_pilot.md) development.csv and validation crops under artifacts/scout. Only the validation rows are embedded. Keep models/ViT-B-16.pt and the pinned checkout in artifacts/clip_reference. The encoder checks the model checksum and revision. Python 3.11 with torch, torchvision, Pillow, NumPy and PyYAML is needed for encoding. The first command used the existing CPU environment. The application environment can perform both remaining steps without torch.

```powershell
$env:OMP_NUM_THREADS = "4"
.venv/Scripts/python.exe -m scripts.evaluation.embed_validation
$env:OPENBLAS_NUM_THREADS = "1"
.venv-main/Scripts/python.exe -m scripts.evaluation.appearance --query 0
.venv-main/Scripts/python.exe -m scripts.evaluation.view_appearance
```

Open artifacts/scout/appearance.html locally. Keep the sibling pilot_crops folder private. The viewer can show or hide reference labels and filter incorrect first results. Search indexes only other cameras. It returns ranked suggestions by default. Optional --threshold and --margin enable explicit rejection trials written separately to search_trial.json. No cutoff was learned from SCOUT.

## Validation results

All runs use 42 validation track IDs, eight cameras, 187 query views and 1,280-dimensional unit vectors. The original crop gallery contains two other samples per view. For the controlled comparison the candidate set has one entry per annotated camera and ID before excluding the query camera. The single-crop control uses the first sample. The three-crop approach averages unit vectors and normalizes the mean for both query and gallery.

| Protocol | Rank-1 | Rank-5 | Rank-10 | mAP |
|---|---:|---:|---:|---:|
| Original crop protocol, 374 gallery images | 40.64% | 73.80% | 81.82% | 25.02% |
| Single crop per view | 47.59% | 72.73% | 81.28% | 28.84% |
| Three crops per view | 74.33% | 88.24% | 93.05% | 54.79% |

The three-crop method retrieved the correct ID first for 139 queries and missed 48. These groups use reference annotations. The measurements exclude detector and tracker errors and cannot establish end-to-end accuracy. No sealed test or faculty images were scored.

CPU extraction took about 102 seconds for 561 images. Median in-memory search was about 0.20 ms on this run. The JSON report includes 56 directed camera pairs, counts and top-five outcomes. Pair metrics restrict queries to those with a positive in that target camera. Latencies are local observations.

Next, compare the same frozen descriptors using independent camera geometry and predeclared timing assumptions. Keep unknown camera relationships eligible. Never infer topology or thresholds from the held-out tracks.
