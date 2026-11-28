"""Library-independent pose inference contract for one RGB frame."""
from dataclasses import dataclass
from typing import Literal, Protocol

Profile = Literal["body", "wholebody", "high_detail"]
Device = Literal["cpu", "gpu"]


@dataclass(frozen=True)
class Frame:
    width: int
    height: int
    rgb: bytes  # contiguous RGB8, top-left origin

    def __post_init__(self):
        if self.width <= 0 or self.height <= 0 or len(self.rgb) != self.width * self.height * 3:
            raise ValueError("Expected a positive-sized packed RGB8 frame")


@dataclass(frozen=True)
class Topology:
    group: str
    landmark_names: tuple[str, ...]
    connections: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Landmark:
    x: float
    y: float
    z: float | None  # model-relative depth, not a calibrated measurement
    confidence: float | None  # native visibility, when available
    presence: float | None


@dataclass(frozen=True)
class LandmarkGroup:
    name: str
    points: tuple[Landmark, ...]


@dataclass(frozen=True)
class ModelMetadata:
    model_id: str
    version: str
    profile: Profile
    runtime: str
    runtime_version: str
    requested_device: Device
    effective_device: Device
    fallback_reason: str | None


class PoseEstimator(Protocol):
    def initialize(self) -> ModelMetadata: ...
    def schema(self) -> tuple[Topology, ...]: ...
    def infer(self, frame: Frame) -> tuple[LandmarkGroup, ...]: ...
    def release(self) -> None: ...


class BackendUnavailable(RuntimeError):
    pass


def select_verified_device(requested: Device, allow_cpu_fallback: bool,
                           gpu_failure: str | None) -> tuple[Device, str | None]:
    if requested == "cpu" or gpu_failure is None:
        return requested, None
    if not allow_cpu_fallback:
        raise BackendUnavailable(gpu_failure)
    return "cpu", gpu_failure
