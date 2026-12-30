# Scope and V1 Definition

**Document:** `archive/project-history/planning/scope_and_definition.md`<br>
**Status:** Draft for team review and approval  
**Purpose:** Establish the exact project scope before implementation begins.

---

## 1. Purpose

This document defines the first implementation boundary of the **Topology-Aware Multi-Camera Person Re-Identification** project.

The overall project vision contains advanced research directions such as quality-aware association, pose/body cues, temporal and motion reasoning, learned camera topology, dynamic graph updates, efficient topology-constrained search, and trajectory analysis. Those directions remain part of the long-term project roadmap.

However, **V1 will not implement the entire research vision**.

V1 will first establish a complete and measurable **multi-camera person Re-ID baseline**. The baseline must be working before advanced research layers are introduced.

> **Build the baseline first. Validate it. Then add research complexity incrementally.**

No work outside the approved V1 boundary should begin without an explicit team decision to revise this scope.

---

# 2. Project Identity

## 2.1 Project Name

**Topology-Aware Multi-Camera Person Re-Identification System**

The name describes the long-term direction. Implementation is intentionally incremental.

## 2.2 Immediate V1 Identity

For V1, the project is:

> **A multi-camera person Re-Identification baseline that detects and tracks people independently in multiple cameras, generates visual person representations, associates corresponding observations across cameras, and maintains anonymous global person identities.**

The topology-aware part of the project is deliberately deferred to later versions.

---

# 3. V1 Problem Statement

A person can be continuously tracked inside a single camera, but when that person leaves one camera and later appears in another, the system must determine whether the observations belong to the same person.

This cross-camera problem is difficult because camera views may differ in viewpoint, scale, lighting, pose, background, image quality, and appearance.

For V1:

> **Given raw CCTV video from multiple fixed campus cameras, detect and track people independently within each camera, generate a visual representation for each person tracklet, and associate corresponding tracklets across cameras so that the same person receives a consistent anonymous global identity.**

V1 therefore focuses on the **core cross-camera identity pipeline**, not advanced topology-aware or multi-signal reasoning.

---

# 4. V1 Objective

The first objective is to establish the following end-to-end baseline:

```text
Raw multi-camera CCTV video
        ↓
Person Detection
        ↓
Camera-local Tracking
        ↓
Local Tracklets
        ↓
Person Observations / Crops
        ↓
Re-ID Embeddings
        ↓
Cross-camera Similarity
        ↓
Cross-camera Matching
        ↓
Anonymous Global Identity
        ↓
Basic Cross-camera History
```

The baseline should be understandable, reproducible, and measurable.

---

# 5. V1 Deliverable

V1 must produce a working multi-camera person Re-ID baseline for a small campus-like camera network.

The system must be able to:

1. Read recorded video from multiple cameras.
2. Preserve camera identifiers and source timestamps.
3. Detect people.
4. Track detected people independently within each camera.
5. Construct camera-local tracklets.
6. Select usable person observations/crops from tracklets.
7. Generate full-body Re-ID embeddings.
8. Compare observations/tracklets across cameras.
9. Associate corresponding tracklets.
10. Assign persistent anonymous global person IDs.
11. Maintain a basic history of cameras and timestamps for each global identity.
12. Produce a basic observed cross-camera trajectory/history suitable for demonstration and evaluation.

V1 prioritizes **correctness and experimental validity** over advanced optimization and strict real-time performance.

---

# 6. V1 In-Scope Features

## 6.1 Raw CCTV Input

### Included
- Recorded CCTV-style video.
- Multiple camera inputs.
- Camera ID metadata.
- Source timestamps where available.
- Independent processing of each camera.
- Chronological interpretation of recorded footage.

### V1 assumption

Offline recorded footage is the primary input mode.

Live camera streams are not a V1 requirement.

---

## 6.2 Person Detection

### Included
- Person detection on raw frames.
- Bounding boxes.
- Detection confidence.
- Person-only filtering.

### Initial approach

Use a strong pretrained person detector.

The exact detector checkpoint and configuration remain implementation choices to validate.

### Not required in V1
- Training a detector from scratch.
- Extensive detector architecture research.
- Detector fine-tuning unless a later V1 experiment shows it is necessary.

---

## 6.3 Camera-local Tracking

### Included
- Tracking-by-detection.
- Camera-local track IDs.
- Track continuity.
- Tracklet construction.
- Handling of normal short detection gaps supported by the selected tracker.

### Critical distinction

A local track ID is not a global identity.

Example:

```text
C01 / Track_17
C02 / Track_41
C03 / Track_08
```

may eventually map to:

```text
Person_001
```

through cross-camera association.

---

## 6.4 Tracklets

A tracklet represents a local tracking history inside one camera.

Minimum working representation:

```text
tracklet_id
camera_id
local_track_id
start_time
end_time
observations
```

A sufficiently long local disappearance may create a new tracklet.

This does **not** automatically create a new global person.

---

## 6.5 Person Observations / Crops

### Included
- Bounding-box-based person crops.
- Representative observations.
- Observation timestamps.
- Source tracklet references.
- Avoiding unnecessary processing of every frame.

The exact observation-selection method can initially be simple and improved later.

---

## 6.6 Re-ID Representation

Re-ID is the primary V1 identity representation.

### Included
- Pretrained full-body person Re-ID model.
- Person crop → embedding.
- Embedding normalization.
- Similarity computation.
- Cross-camera retrieval/matching.

### Working candidate

The current candidate is a SOLIDER/Swin-based Re-ID model, with other architectures such as TransReID or CLIP-ReID available for later comparison if justified.

The exact model is **not permanently locked** until the implementation, hardware, data volume, and baseline performance are checked.

---

## 6.7 Re-ID Fine-tuning

The project should establish a pretrained baseline first and then fine-tune for the campus domain.

```text
Pretrained Re-ID
        ↓
Baseline evaluation
        ↓
Campus-specific data
        ↓
Fine-tuning
        ↓
Held-out evaluation
```

The first runnable pipeline must work before campus fine-tuning is treated as a dependency.

---

## 6.8 Cross-camera Matching

Given:

```text
C01 / Track_17
C02 / Track_41
```

V1 computes the Re-ID similarity and determines whether they correspond to the same person.

The V1 association mechanism should remain simple and explainable and rely primarily on appearance/Re-ID similarity.

The acceptance threshold should be tuned on validation data rather than fixed arbitrarily for final evaluation.

---

## 6.9 Global Identity Assignment

When tracklets are associated:

```text
C01 / Track_17
        ↓
C02 / Track_41
        ↓
C03 / Track_08
        ↓
Person_001
```

### Included
- Anonymous global IDs.
- Linking multiple local tracklets to one global identity.
- Creating a new anonymous identity when no sufficiently reliable existing match exists.
- Basic identity history.

### Excluded
- Face recognition.
- Real-world names.
- Student/person database integration.

---

## 6.10 Basic Cross-camera History

V1 should record enough information to demonstrate where a person was observed:

```text
Person_001

10:02:14 — C01
10:02:42 — C02
10:03:16 — C03
```

This is an observed history, not advanced trajectory inference.

---

# 7. Explicit V1 Exclusions

The following are explicitly deferred.

## 7.1 Topology-aware association

Not in V1:
- Learned camera topology.
- Topology-constrained candidate generation.
- Camera-transition probability models.
- Topology-based identity scoring.
- Dynamic graph updates.

---

## 7.2 Dynamic graph modeling

Not in V1:
- Dynamic directed graph learning.
- Confidence-decaying camera edges.
- Automatic graph discovery.
- Graph correction from feedback.
- Topology-based search restriction.

A simple camera configuration may exist for managing input videos, but that is not the research topology system.

---

## 7.3 Quality-aware fusion

Not in V1:
- Quality-weighted identity fusion.
- Quality-dependent appearance weighting.
- Learned quality models.
- Multi-factor quality fusion.

Basic checks may be used to reject unusable files or crops, but quality is not an identity-fusion signal in V1.

---

## 7.4 Pose-aware association

Not in V1:
- Pose-based identity scoring.
- Body-structure fusion.
- Learned pose/Re-ID fusion.

A separate exploratory pose notebook can exist if useful, but pose must not become a V1 dependency.

---

## 7.5 Advanced temporal reasoning

Not in V1:
- Learned transition-time distributions.
- Probabilistic temporal compatibility.
- Advanced temporal re-ranking.

Source timestamps remain part of the baseline data contract, but V1 does not claim topology-aware temporal reasoning.

---

## 7.6 Motion-aware association

Not in V1:
- Motion-based identity scoring.
- Direction-aware cross-camera matching.
- Velocity-based identity association.
- Advanced trajectory prediction.
- Optical-flow-based identity reasoning.

Basic track trajectories may be retained for debugging.

---

## 7.7 Advanced global identity reasoning

Not in V1:
- Complex identity conflict resolution.
- Automatic identity merging/restructuring.
- Long-horizon probabilistic identity reasoning.
- Advanced deferred association.

V1 uses a simple global identity registry with explicit matching decisions.

---

## 7.8 Advanced search

Not in V1:
- Natural-language / LLM search.
- LLM identity reasoning.
- Topology-constrained search.
- Complex semantic search.

Basic retrieval required to demonstrate the baseline may be added without changing the V1 identity scope.

---

## 7.9 Production-scale infrastructure

Not in V1:
- Microservices decomposition.
- Kubernetes.
- Distributed processing.
- Multi-GPU orchestration as a requirement.
- Cloud deployment as a requirement.
- Production-scale streaming infrastructure.
- Billion-scale vector infrastructure.

The baseline targets a research-scale GPU-capable machine.

---

# 8. V1 Non-goals

The following statements are explicit non-goals:

1. V1 is not the complete topology-aware research system.
2. V1 is not a graph-learning system.
3. V1 is not a face-recognition system.
4. V1 is not a real-world person-name identification system.
5. V1 is not required to be perfectly real-time.
6. V1 does not require training a Re-ID model from scratch.
7. V1 does not need to solve every difficult Re-ID condition.
8. V1 is not a production surveillance platform.
9. V1 must not claim improvements from research layers that have not yet been implemented and tested.
10. V1 must not expand simply because a future feature looks interesting.

---

# 9. Version Roadmap

## V1 — Multi-Camera Person Re-ID Baseline

### Goal

Build the core identity pipeline:

```text
Video
 ↓
Detection
 ↓
Tracking
 ↓
Tracklets
 ↓
Re-ID
 ↓
Cross-camera matching
 ↓
Global Person ID
 ↓
Basic observed history
```

### Main research question

Can a pretrained/fine-tuned full-body Re-ID representation provide a working baseline for cross-camera person matching in the campus environment?

### Main evaluation

- Cross-camera Rank-1.
- Rank-5.
- mAP.
- Basic identity-association correctness.

---

## V2 — Context-Enhanced Association

Add contextual signals after the baseline is stable:

```text
V1
 +
Quality
 +
Pose/body features
 +
Temporal consistency
 +
Motion
```

### Goal

Determine whether contextual evidence improves association beyond appearance-only Re-ID.

Example progression:

```text
Appearance
    ↓
Appearance + Quality
    ↓
Appearance + Quality + Pose
    ↓
Appearance + Quality + Pose + Temporal + Motion
```

### Evaluation

- Rank-1 / Rank-5 / mAP.
- IDF1.
- ID switches.
- Identity precision/recall.
- Difficult-condition analysis.
- Ablation study.

---

## V3 — Topology-aware Association

Add the principal topology research layer:

```text
V2
 +
Static camera metadata
 +
Learned directed camera transitions
 +
Transition statistics
 +
Topology confidence
 +
Topology-aware candidate generation
 +
Dynamic topology updates
```

### Goal

Determine whether learned camera topology can reduce unnecessary candidate search and/or reduce cross-camera identity errors.

### Core mechanism

```text
High-confidence association
        ↓
Camera transition evidence
        ↓
Learned topology
        ↓
Candidate camera restriction/prioritization
        ↓
Future association
```

---

## Future Research

Only add advanced features when experiments or project time justify them.

Possible future directions:
- Learned association rankers.
- Advanced graph-learning methods.
- More sophisticated probabilistic topology.
- Learned quality estimation.
- Advanced temporal modeling.
- Learned motion reasoning.
- Advanced pose/Re-ID fusion.
- Large-scale vector retrieval.
- Live multi-camera operation.
- Multi-GPU/distributed processing.
- Natural-language search.
- Production deployment.

These are not V1 commitments.

---

# 10. V1 Dataset Strategy

The V1 dataset strategy has two complementary parts.

## 10.1 Public Re-ID benchmark

Use an established public person Re-ID dataset to establish a broader baseline where suitable.

Candidate datasets include:
- Market-1501.
- MSMT17.
- CUHK03.
- Other validated person Re-ID benchmarks.

The exact public dataset selection remains open until task structure, annotations, licensing, and relevance are verified.

---

## 10.2 Controlled campus-like dataset

The project will also collect controlled campus-like footage for domain-specific evaluation.

Initial collection target:

```text
~5 participants
~4 cameras
multiple routes
multiple sessions
held-out evaluation sessions
```

Planned conditions may include:
- Normal walking.
- Similar clothing/uniform.
- Different lighting.
- Temporary occlusion.
- People crossing.
- Opposite direction.
- Stopping.
- Direction change.
- Long temporal gaps.
- Camera overlap.

For V1, these conditions are primarily evaluation scenarios. V1 does not automatically implement a special algorithm for each condition.

---

# 11. V1 Dataset Ground Truth

Ground-truth records should preserve:

```text
person_id
camera_id
route_id
condition
entry_timestamp
exit_timestamp
bounding_box / track reference
direction where available
```

The ground truth should allow the team to determine whether the same person was correctly associated across cameras.

---

# 12. Train / Validation / Test Rules

Do not randomly split adjacent frames from the same video across train and test.

Preferred:

```text
TRAIN
 ↓
fine-tuning

VALIDATION
 ↓
threshold / configuration selection

TEST
 ↓
final evaluation
```

Use recording-session or route-instance separation to avoid near-duplicate leakage.

The test set remains untouched until final evaluation.

---

# 13. V1 Success Definition

V1 is successful when all of the following are true.

## Functional success

- Multiple camera videos can be loaded.
- People can be detected.
- Camera-local tracking produces tracklets.
- Person crops/observations are produced.
- Re-ID embeddings are generated.
- Cross-camera matching works.
- Anonymous global IDs are maintained.
- A basic cross-camera history can be reconstructed.

## Research success

The system supports an actual quantitative comparison between:

```text
Pretrained Re-ID
        vs
Campus-fine-tuned Re-ID
```

on a held-out evaluation set.

At minimum, report:

- Rank-1.
- Rank-5.
- mAP.

## Engineering success

- Code is modular.
- Configuration is reproducible.
- Local IDs and global IDs are separate.
- Data/results can be inspected.
- Private CCTV data is outside GitHub.
- The faculty-facing end-to-end notebook/demo works.
- Critical components have basic tests.

---

# 14. V1 Acceptance Demonstration

A minimal successful run should demonstrate:

```text
Camera C01
    ↓
Person detected
    ↓
C01 / Track_01
    ↓
Re-ID embedding
    ↓
Person leaves C01

Camera C02
    ↓
Person detected
    ↓
C02 / Track_07
    ↓
Re-ID embedding
    ↓
Cross-camera matching
    ↓
MATCH
    ↓
Person_001
```

Then, if the person appears in C03:

```text
C03 / Track_04
    ↓
cross-camera Re-ID
    ↓
MATCH
    ↓
Person_001
```

Result:

```text
Person_001

C01 → C02 → C03

10:02:14
10:02:42
10:03:16
```

If this works reproducibly and can be evaluated against ground truth, V1 has met its core objective.

---

# 15. Scope-Control Rule

Whenever a new feature is proposed, ask:

> **Is this required for the V1 acceptance criteria?**

If not, it should be deferred unless the team explicitly revises this document.

Examples:

| Proposal | V1 decision |
|---|---|
| Add topology now | Defer to V3 |
| Add quality-aware fusion | Defer to V2 |
| Add pose-based matching | Defer to V2 |
| Add dynamic graph learning | Defer to V3 |
| Add LLM search | Defer |
| Improve baseline Re-ID | Allowed within V1 |
| Fix tracking failures | Allowed within V1 |
| Improve cross-camera baseline matching | Allowed within V1 |

---

# 16. Relationship to the Technical Master Document

The broader technical master document describes the **eventual complete project architecture**.

This scope document defines the **first implementation boundary**.

The relationship is:

```text
Technical Master
       ↓
Long-term architecture
       ↓
┌──────┴───────┐
↓              ↓
V1             Future versions
baseline       V2 / V3 / future
```

The master architecture remains:

```text
Detection
 ↓
Tracking
 ↓
Tracklets
 ↓
Re-ID / Pose / Quality
 ↓
Temporal / Motion
 ↓
Topology
 ↓
Association
 ↓
Global Identity
 ↓
Trajectory
 ↓
Search
```

V1 intentionally implements only the core:

```text
Detection
 ↓
Tracking
 ↓
Tracklets
 ↓
Re-ID
 ↓
Cross-camera Matching
 ↓
Global Identity
```

Therefore:

> **The Technical Master describes where the project is going. This document defines where implementation starts.**

---

# 17. Team Approval Checklist

Before V1 implementation begins, every team member must agree that:

- [ ] V1 is a multi-camera person Re-ID baseline.
- [ ] The problem statement is accepted.
- [ ] Detection is in scope.
- [ ] Camera-local tracking is in scope.
- [ ] Tracklets are in scope.
- [ ] Re-ID embeddings are in scope.
- [ ] Cross-camera matching is in scope.
- [ ] Anonymous global IDs are in scope.
- [ ] Topology-aware association is deferred.
- [ ] Quality-aware fusion is deferred.
- [ ] Dynamic graph modeling is deferred.
- [ ] Advanced pose/temporal/motion fusion is deferred.
- [ ] V2 and V3 boundaries are understood.
- [ ] V1 success criteria are accepted.
- [ ] New features will not be silently added to V1.
- [ ] Coding beyond the approved V1 baseline starts only after this scope receives team approval.

---

# 18. Final Scope Decision

## V1

> **Build and evaluate a multi-camera person Re-ID baseline.**

```text
RAW CCTV
   ↓
DETECTION
   ↓
LOCAL TRACKING
   ↓
TRACKLETS
   ↓
PERSON CROPS
   ↓
RE-ID EMBEDDINGS
   ↓
CROSS-CAMERA MATCHING
   ↓
GLOBAL PERSON IDs
   ↓
BASIC OBSERVED HISTORY
```

## V2

> **Add quality, pose, temporal, and motion context to improve association.**

## V3

> **Add the learned, dynamic, topology-aware camera reasoning layer.**

## Future

> **Add advanced research and production features only when justified by experiments and available project time.**

---

# 19. Approval Statement

Once approved, this document becomes the **scope gate for V1 implementation**.

> **No advanced research layer should be treated as a V1 requirement, and V1 implementation should not expand beyond this boundary without an explicit team scope decision.**

Save this document as:

```text
archive/project-history/planning/scope_and_definition.md
```
