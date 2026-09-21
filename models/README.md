# Model Files

Model weights are local or externally managed and must not be committed to Git.

## V1 Models

- Person detector: approved Ultralytics YOLOv8 checkpoint/configuration.
- Camera-local tracker: ByteTrack configuration; tracker weights are not expected in this directory.
- Re-ID baseline: OSNet checkpoint and preprocessing configuration.

Store weights under a local model root configured through `.env` or the project configuration. Keep the source, license/access terms, checkpoint identifier, model version, expected filename, and preprocessing details in documentation or experiment records.

Embedding records must retain the model name, model version, embedding dimension, preprocessing version, and normalization state. Future model comparisons must not overwrite or silently mix OSNet embeddings with another model's vectors.

Do not commit `*.pt`, `*.pth`, `*.bin`, or `*.safetensors` files, private credentials, or downloaded datasets.
