# V2 / V3 Future Work Backlog

## Overview
This document defines the roadmap beyond the Baseline V1. V1 proves the end-to-end software mechanics (ingestion -> detection -> tracking -> embedding -> search -> basic association). V2 and V3 will introduce the core research novelties: topological awareness and advanced association logic.

## V2: Topology-Aware Graph Association
- **Graph Construction**: Define cameras as nodes and spatial connections as edges, weighted by transition probabilities or spatial distance.
- **Spatiotemporal Validation**: Reject visually similar identity matches if they violate the physical topology (e.g., transition time is impossibly short given the camera graph distance).
- **Graph Optimization**: Use algorithms (e.g., Min-Cost Flow or Graph Neural Networks) to perform global optimal association rather than greedy pairwise matching.

## V3: Quality-Aware Fusion and Fine-Tuning
- **Quality Estimation**: Implement an ensemble or heuristic to score crop quality (occlusion, blur, pose).
- **Dynamic Weighting**: Weight the embeddings based on quality when calculating distances or updating identity states.
- **Model Fine-Tuning**: Fine-tune OSNet (or a modern ViT ReID model) on the specific campus dataset to adapt to specific camera angles and lighting conditions.

## Extended Features
- **Real-Time Streaming API**: Migrate from batch offline processing to a streaming message queue architecture (Kafka/RabbitMQ).
- **Multi-Object Tracking (MOT) Upgrades**: Evaluate BoT-SORT or StrongSORT in place of BYTETrack if occlusion handling needs improvement.
