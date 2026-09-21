# Project Data

This directory contains local or private project data. Only this README and lightweight schemas or documentation should be committed.

## Directories

- `raw/`: original recorded videos and untouched source inputs. Never modify raw files in place.
- `processed/`: derived frames, normalized metadata, and intermediate outputs.
- `crops/`: representative person crops generated from tracklets.
- `annotations/`: dataset labels, camera mappings, split manifests, and annotation schemas.
- `videos/` and `generated/`: optional local directories for video derivatives and generated data.

Large files, CCTV recordings, participant data, generated crops, embeddings, and private annotations must remain outside Git. Use the dataset setup guide for the expected local layout and access procedure.

Every processed run should retain enough metadata to identify its source dataset, camera, session, timestamp convention, configuration, and software revision. Final-test data must remain separated from training and validation data.

Do not place real names, credentials, private stream URLs, or sensitive participant information in tracked files.
