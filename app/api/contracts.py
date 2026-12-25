"""Shared HTTP contracts for native workers and Streamlit."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Camera = Annotated[int, Field(ge=0, le=7)]
Stage = Literal["tracking", "association", "evaluation"]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Source(Body):
    camera: Camera
    file: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,90}\.(mp4|avi|mov|mkv)$"
    )
    offset_us: int = 0
    frames: int | None = Field(None, gt=0)
    sha256: str | None = Field(None, pattern="^[a-f0-9]{64}$")


class Registration(Body):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "mode": "scout",
                    "sources": [{"camera": 1}, {"camera": 2}],
                    "start": 8400,
                    "end": 8420,
                },
                {
                    "mode": "video",
                    "sources": [{"camera": 0, "file": "entry.mp4"}],
                    "start": 0,
                    "end": 40,
                },
            ]
        }
    )
    mode: Literal["scout", "video", "saved"]
    sources: list[Source] = Field(min_length=1, max_length=8)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    encoder_id: str | None = Field(None, pattern="^[a-f0-9]{64}$")
    graph_id: str | None = Field(None, pattern="^[a-f0-9]{64}$")
    parent_id: str | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.graph_id and self.mode != "video":
            raise ValueError("Only video recordings accept custom graphs")
        if self.parent_id is not None:
            if str(UUID(self.parent_id)) != self.parent_id or not self.encoder_id:
                raise ValueError("Re-encoding requires a parent UUID and encoder ID")
        if self.mode == "saved" and self.encoder_id:
            raise ValueError("Saved import uses the original model")
        cameras = [s.camera for s in self.sources]
        if len(set(cameras)) != len(cameras) or self.end <= self.start:
            raise ValueError("Duplicate cameras or empty frame range")
        if any(s.frames or s.sha256 for s in self.sources):
            if (
                self.mode != "video"
                or self.start != 0
                or any(not s.frames or not s.sha256 for s in self.sources)
                or max(s.frames for s in self.sources) != self.end
            ):
                raise ValueError("Invalid recording manifest")
        if self.mode == "video":
            if any(not s.file for s in self.sources):
                raise ValueError("Expected video filenames")
        elif (
            any(s.file or s.offset_us for s in self.sources)
            or self.start < 7800
            or self.end > 9600
        ):
            raise ValueError("SCOUT validation only")
        if self.mode == "saved" and (
            cameras != list(range(8)) or (self.start, self.end) != (7800, 9600)
        ):
            raise ValueError("Expected full Phase 5.2 validation inputs")
        return self


class Job(Body):
    id: str
    status: Literal["pending", "running", "completed", "failed"]
    attempt: int
    checkpoint: dict[Stage, int]
    error: str | None
    payload: Registration
    model_id: str | None
    graph_id: str | None


class Lease(Body):
    token: UUID


class Claim(Lease):
    queued: bool = False


class Progress(Lease):
    stage: Stage | None = None
    error: str | None = Field(default=None, min_length=1, max_length=200)


class Search(Body):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "model_id": "use-model-id-from-run",
                    "track": "use-key-from-tracks",
                    "limit": 10,
                }
            ]
        }
    )
    track: str | None = Field(default=None, min_length=1, max_length=160)
    vector: list[float] | None = Field(default=None, min_length=1280, max_length=1280)
    model_id: str = Field(min_length=1, max_length=128)
    exclude: list[Camera] = Field(default_factory=list, max_length=8)
    limit: int = Field(default=10, ge=1, le=100)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if (self.track is None) == (self.vector is None) or len(
            set(self.exclude)
        ) != len(self.exclude):
            raise ValueError("Provide one query and distinct camera exclusions")
        if self.vector is not None and not 0 < sum(v * v for v in self.vector) < float(
            "inf"
        ):
            raise ValueError("Invalid vector norm")
        return self


class Hit(Body):
    track: str
    camera: Camera
    identity: str
    cosine: float


class History(Body):
    identity: str
    timeline: list[dict]
    crops: list[dict]
    links: list[dict]
    confidence: float | None
