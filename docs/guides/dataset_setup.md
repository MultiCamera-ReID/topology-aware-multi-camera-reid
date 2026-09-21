# Dataset Setup

## Data policy

Raw video, private participant information, generated crops, annotations containing sensitive data, and derived embeddings remain outside Git. The repository tracks only documentation and lightweight schemas.

## V1 dataset roles

- Public person Re-ID datasets support baseline model development and quantitative comparison.
- The project campus-like dataset supports domain demonstration and end-to-end multi-camera evaluation.
- A campus test split must not be used for training or model selection.

## Expected metadata

Each recorded sequence should retain:

- camera identifier
- source video identifier
- source timestamp or frame index
- participant or anonymous ground-truth identity for evaluation only
- route and transition information where available
- recording condition and session identifier

## Local layout

Place private data under the ignored directories described by `data/README.md`. Keep model weights under the local model directory described by `models/README.md`.

Do not add private camera URLs, raw videos, model weights, or participant data to configuration files or pull requests.
