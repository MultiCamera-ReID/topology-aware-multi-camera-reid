> Superseded by [ADR 0005](0005-scout-clip-reid.md).

# ADR 0004: Use OSNet as the V1 Re-ID Baseline

- Status: Superseded
- Date: 2026-09-21

## Decision

Use a pretrained OSNet full-body model as the initial V1 Re-ID baseline.

## Rationale

A pretrained baseline enables measurable comparison and keeps V1 focused on reliable detection, tracking, observation generation, embedding storage, and appearance association before research extensions are added.

## Consequences

Weights remain external to Git. Embedding records must include model name and version. Pose, quality, topology, and advanced fusion are deferred until the baseline is evaluated.
