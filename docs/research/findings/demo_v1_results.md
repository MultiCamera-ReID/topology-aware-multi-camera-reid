# Demo V1 Evaluation Results

## Overview
This document summarizes the end-to-end evaluation metrics for the `projectdemo1` dataset using the Baseline V1 pipeline.

**Date**: 2026-10-01
**Software Revision**: Baseline V1 (Phase 18 Freeze)

## Dataset summary
- **Dataset**: `projectdemo1`
- **Cameras**: 2
- **Videos**: 2 processed successfully
- **Annotated Routes**: N/A for this initial freeze

## Pipeline Statistics
- **Total Tracklets Generated**: 34
- **High-Quality Observations Extracted**: 88
- **OSNet Embeddings Generated**: 88
- **Total Cross-Camera Matches Attempted/Recorded**: 272
- **Unique Global Identities Clustered**: 21

## Observations & Limitations
1. **Appearance Only**: Association relies strictly on appearance (OSNet cosine distance) and basic temporal filtering. It lacks topological context, so similar-looking individuals across cameras might be erroneously linked if they appear at similar times.
2. **Quality Variation**: No dynamic quality weighting is used; heavily occluded crops still contribute equally to the average embedding.
3. **No Spatiotemporal Graph**: True topological awareness (as planned for V2/V3) is not yet integrated.
4. **Demonstration Dataset limitation**: `projectdemo1` is very small and serves primarily as a software validation set rather than a statistical evaluation set.

## Next Steps
These results conclude Phase 15. The pipeline is fully functional end-to-end. Future work should focus on integrating graph-based association logic and applying the system to larger, formally annotated datasets (e.g., Campus dataset).
