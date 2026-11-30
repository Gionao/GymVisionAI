"""API v1 request and response contracts."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
State = Literal["queued", "running", "completed", "failed", "cancelled", "interrupted"]
CameraKind = Literal["usb", "integrated", "virtual", "capture_card", "ip", "iphone", "rtmp", "smartphone"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class AthleteInput(Input):
    pseudonym: Label
    adult_test: Literal[True]
    external_system: str | None = Field(default=None, min_length=1, max_length=64)
    external_id: str | None = Field(default=None, min_length=1, max_length=128)

    @model_validator(mode="after")
    def external_pair(self):
        if (self.external_system is None) != (self.external_id is None):
            raise ValueError("external_system and external_id must be provided together")
        return self


class AthleteView(BaseModel):
    id: UUID
    pseudonym: str
    external_system: str | None
    external_id: str | None
    created_at: datetime


class ConsentInput(Input):
    granted: bool = Field(strict=True)


class ConsentView(BaseModel):
    id: UUID
    athlete_id: UUID
    granted: bool
    created_at: datetime


class CameraInput(Input):
    label: Label
    kind: CameraKind
    enabled: bool = Field(default=True, strict=True)


class CameraView(CameraInput):
    model_config = ConfigDict(extra="ignore")
    id: UUID
    created_at: datetime


class CaptureView(BaseModel):
    id: UUID
    camera_id: UUID
    athlete_id: UUID
    created_at: datetime
    ended_at: datetime | None


class AnalysisInput(Input):
    apparatus: Label | None = None
    video_id: UUID
    model_id: str = Field(default="mediapipe-pose-lite", min_length=1, max_length=64)
    profile: Literal["body", "wholebody", "high_detail"] = "body"
    requested_device: Literal["cpu", "gpu"] = "cpu"
    allow_cpu_fallback: bool = Field(default=False, strict=True)
    roi: tuple[float, float, float, float] | None = None
    smoothing_alpha: float | None = Field(default=None, gt=0, le=1)
    reset_frames: list[int] = Field(default_factory=list, max_length=100)
    max_edge: int = Field(default=1280, ge=32, le=1920)

    @model_validator(mode="after")
    def validate_configuration(self):
        if self.roi is not None:
            left, top, right, bottom = self.roi
            if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
                raise ValueError("Invalid normalized ROI")
        if any(index < 0 for index in self.reset_frames):
            raise ValueError("Reset frame indices must be nonnegative")
        self.reset_frames = sorted(set(self.reset_frames))
        if self.requested_device == "gpu" and not self.allow_cpu_fallback:
            raise ValueError("The selected pose adapters require an explicit CPU fallback")
        return self


class JobView(BaseModel):
    id: UUID
    video_id: UUID
    state: State
    cancel_requested: bool
    created_at: datetime
    heartbeat_at: datetime | None
    finished_at: datetime | None


class VideoView(BaseModel):
    id: UUID
    athlete_id: UUID
    sha256: str
    media_metadata: dict
    size_bytes: int
    created_at: datetime


class ArtifactView(BaseModel):
    id: UUID
    kind: str
    sha256: str
    size_bytes: int


class RunView(BaseModel):
    id: UUID
    state: State
    video_sha256: str
    model_version_id: UUID
    code_version: str
    configuration: dict
    schema_id: str | None
    runtime: dict | None
    error_code: str | None
    created_at: datetime
    finished_at: datetime | None
    duration_ms: int | None


class ResultView(BaseModel):
    job: JobView
    run: RunView | None
    artifacts: list[ArtifactView]
