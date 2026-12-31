"""Model-specific, versioned appearance threshold policies (opt-in).

Preserves all existing frozen defaults unchanged. Policies bind to a full model
fingerprint and carry their own SHA-256 fingerprint so cached decisions cannot
be silently reused across incompatible encoders or policy versions.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

SHA = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_MIN_SCORE = 0.85  # equivalent cosine = 0.70 via (cos + 1) / 2
DEFAULT_MARGIN = 0.01  # equivalent cosine delta = 0.02
DEFAULT_REVIEW_MIN_SCORE = 0.80  # equivalent cosine = 0.60
DEFAULT_POLICY_ID = "frozen-default-v1"


@dataclass(frozen=True)
class ThresholdPolicy:
    """Validated score-space threshold policy bound to one appearance model."""

    policy_id: str
    version: str
    model_id: str
    min_score: float
    margin: float
    review_min_score: float
    review_margin: float = 0.0
    score_space: str = "unit_interval"  # (cosine + 1) / 2
    auto_link_enabled: bool = False
    status: str = "experimental"
    description: str = ""

    def __post_init__(self) -> None:
        if not self.policy_id or not self.version:
            raise ValueError("Policy ID and version must be non-empty")
        if self.model_id != "base" and not SHA.fullmatch(self.model_id):
            raise ValueError(f"Invalid model fingerprint: {self.model_id!r}")
        if self.score_space != "unit_interval":
            raise ValueError(f"Unsupported score space: {self.score_space!r}")
        for name in ("min_score", "margin", "review_min_score", "review_margin"):
            val = getattr(self, name)
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"{name} must be a finite number")
            if not math.isfinite(val):
                raise ValueError(f"{name} must be finite")
            if not 0.0 <= float(val) <= 1.0:
                raise ValueError(f"{name} must lie in [0, 1], got {val}")
        if self.review_min_score > self.min_score:
            raise ValueError("review_min_score must not exceed min_score")
        if not isinstance(self.auto_link_enabled, bool):
            raise ValueError("auto_link_enabled must be boolean")

    @property
    def cosine_threshold(self) -> float:
        return round(2.0 * self.min_score - 1.0, 6)

    @property
    def cosine_margin(self) -> float:
        return round(2.0 * self.margin, 6)

    @property
    def review_cosine_threshold(self) -> float:
        return round(2.0 * self.review_min_score - 1.0, 6)

    @property
    def fingerprint(self) -> str:
        payload = asdict(self)
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    @property
    def identity(self) -> str:
        return f"{self.policy_id}:{self.fingerprint}"

    def check_model(self, model_id: str) -> None:
        if self.model_id != model_id:
            raise ValueError(
                f"Threshold policy {self.policy_id} expects model {self.model_id}, "
                f"got {model_id}"
            )


def frozen_default_policy(model_id: str = "base") -> ThresholdPolicy:
    """Return the unchanged legacy frozen baseline policy."""
    return ThresholdPolicy(
        policy_id=DEFAULT_POLICY_ID,
        version="v1",
        model_id=model_id,
        min_score=DEFAULT_MIN_SCORE,
        margin=DEFAULT_MARGIN,
        review_min_score=DEFAULT_REVIEW_MIN_SCORE,
        review_margin=0.0,
        auto_link_enabled=True,
        status="production_default",
        description="Unchanged frozen ViT-B/16 baseline thresholds.",
    )


def score_from_cosine(cosine: float) -> float:
    """Convert raw cosine similarity in [-1, 1] to unit-interval score [0, 1]."""
    if isinstance(cosine, bool) or not math.isfinite(cosine):
        raise ValueError("Cosine similarity must be finite")
    return (max(-1.0, min(1.0, float(cosine))) + 1.0) / 2.0


def classify_confidence(
    policy: ThresholdPolicy,
    score: float,
    runner_up_score: float | None = None,
    *,
    topology_conflict: bool = False,
) -> dict:
    """Classify a candidate match into high/medium/low confidence.

    Retrieval ranking remains completely separate: callers may still display
    rejected matches as search results.
    """
    if isinstance(score, bool) or not math.isfinite(score):
        raise ValueError("Candidate score must be finite")
    if runner_up_score is not None and (
        isinstance(runner_up_score, bool) or not math.isfinite(runner_up_score)
    ):
        raise ValueError("Runner-up score must be finite")
    gap = None if runner_up_score is None else score - runner_up_score
    ambiguous = gap is not None and gap < policy.margin

    if topology_conflict:
        return {
            "tier": "low",
            "reason": "topology_conflict",
            "auto_link_eligible": False,
            "review_recommended": False,
            "policy_identity": policy.identity,
        }
    if score >= policy.min_score and not ambiguous:
        return {
            "tier": "high",
            "reason": "meets_threshold_and_margin",
            "auto_link_eligible": policy.auto_link_enabled,
            "review_recommended": not policy.auto_link_enabled,
            "policy_identity": policy.identity,
        }
    if score >= policy.min_score and ambiguous:
        return {
            "tier": "medium",
            "reason": "ambiguous_runner_up",
            "auto_link_eligible": False,
            "review_recommended": True,
            "policy_identity": policy.identity,
        }
    if score >= policy.review_min_score and (
        gap is None or gap >= policy.review_margin
    ):
        return {
            "tier": "medium",
            "reason": "below_auto_threshold",
            "auto_link_eligible": False,
            "review_recommended": True,
            "policy_identity": policy.identity,
        }
    return {
        "tier": "low",
        "reason": "below_review_threshold",
        "auto_link_eligible": False,
        "review_recommended": False,
        "policy_identity": policy.identity,
    }


def load_policy(path: Path, model_id: str) -> ThresholdPolicy:
    """Load and validate an explicit model-bound policy without fallback."""
    if not path.is_file():
        raise FileNotFoundError(f"Threshold policy config not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Malformed threshold policy YAML: {path}") from exc
    if not isinstance(raw, dict) or "policies" not in raw:
        raise ValueError("Invalid threshold policy configuration")
    entries = raw["policies"]
    if not isinstance(entries, dict) or model_id not in entries:
        raise ValueError(f"No threshold policy registered for model {model_id}")
    spec = entries[model_id]
    if not isinstance(spec, dict):
        raise ValueError(f"Invalid policy entry for model {model_id}")
    for key in ("policy_id", "version", "model_id"):
        if not isinstance(spec.get(key), str) or not spec[key].strip():
            raise ValueError(f"Policy field {key!r} must be a non-empty string")
    auto_link = spec.get("auto_link_enabled", False)
    if not isinstance(auto_link, bool):
        raise ValueError(
            f"auto_link_enabled must be a strict boolean, got {auto_link!r}"
        )
    status = spec.get("status", "experimental")
    if not isinstance(status, str) or not status.strip():
        raise ValueError("status must be a non-empty string")
    description = spec.get("description", "")
    if not isinstance(description, str):
        raise ValueError("description must be a string")
    score_space = spec.get("score_space", "unit_interval")
    if not isinstance(score_space, str):
        raise ValueError("score_space must be a string")
    # Reject bools and strings for numeric fields before constructing policy.
    parsed_nums = {}
    for key in ("min_score", "margin", "review_min_score", "review_margin"):
        if key == "review_margin" and key not in spec:
            parsed_nums[key] = 0.0
            continue
        if key not in spec:
            raise ValueError(f"Missing required policy field {key!r}")
        raw_val = spec[key]
        if isinstance(raw_val, bool) or not isinstance(raw_val, (int, float)):
            raise ValueError(f"Policy field {key!r} must be numeric, got {raw_val!r}")
        parsed_nums[key] = float(raw_val)

    policy = ThresholdPolicy(
        policy_id=spec["policy_id"],
        version=spec["version"],
        model_id=spec["model_id"],
        min_score=parsed_nums["min_score"],
        margin=parsed_nums["margin"],
        review_min_score=parsed_nums["review_min_score"],
        review_margin=parsed_nums["review_margin"],
        score_space=score_space,
        auto_link_enabled=auto_link,
        status=status,
        description=description,
    )
    policy.check_model(model_id)
    return policy


def resolve_archive_policy(
    model_id: str, *, policy_path: Path | None = None
) -> ThresholdPolicy:
    """Resolve the active threshold policy for an archive appearance encoder.

    - Frozen baseline keeps legacy defaults unchanged unless an explicit policy
      file overrides it.
    - Non-base (Stage 2 candidate) encoders fail closed if no explicit policy
      file/entry is configured; frozen thresholds are never silently substituted.
    """
    from app.reid.registry import fingerprint, model_config

    frozen_id = fingerprint(model_config())
    env_path = os.getenv("ARCHIVE_REID_POLICY_PATH", "").strip()
    path = (
        policy_path
        if policy_path is not None
        else (Path(env_path) if env_path else None)
    )

    if model_id in ("base", frozen_id):
        canonical = frozen_id if model_id == "base" else model_id
        if path is not None:
            if not path.is_file():
                raise FileNotFoundError(f"Threshold policy config not found: {path}")
            try:
                raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            except yaml.YAMLError as exc:
                raise ValueError(f"Malformed threshold policy YAML: {path}") from exc
            if isinstance(raw, dict) and isinstance(raw.get("policies"), dict):
                if canonical in raw["policies"]:
                    return load_policy(path, canonical)
        return frozen_default_policy(canonical)

    if not SHA.fullmatch(model_id):
        raise ValueError(f"Invalid appearance model fingerprint: {model_id!r}")
    if path is None:
        raise ValueError(
            "Candidate encoder requires an explicit threshold policy via "
            "ARCHIVE_REID_POLICY_PATH"
        )
    return load_policy(path, model_id)


def check_cached_policy(cached_identity: str | None, expected: ThresholdPolicy) -> None:
    """Reject stale cached association decisions from an incompatible policy."""
    if cached_identity != expected.identity:
        raise ValueError(
            f"Stale or incompatible threshold policy: cached={cached_identity!r}, "
            f"expected={expected.identity!r}"
        )
