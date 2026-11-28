"""Coordinate conversion and schema identity for observed landmarks."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite

from ai.pose import Topology
from video_processing.contracts import FrameTransform, VideoFrame


@dataclass(frozen=True)
class Region:
    left: float = 0
    top: float = 0
    right: float = 1
    bottom: float = 1

    def __post_init__(self):
        if not (0 <= self.left < self.right <= 1 and 0 <= self.top < self.bottom <= 1):
            raise ValueError("ROI must be an ordered rectangle within normalized image bounds")

    def bounds(self, frame: VideoFrame):
        from math import ceil, floor

        return (floor(self.left * frame.width), floor(self.top * frame.height),
                ceil(self.right * frame.width), ceil(self.bottom * frame.height))


def original_pixels(x: float, y: float, transform: FrameTransform) -> tuple[float, float]:
    """Invert the right-angle transform in continuous, edge-origin pixel coordinates."""
    width, height = transform.source_width, transform.source_height
    match transform.rotation_ccw:
        case 0:
            return x, y
        case 90:
            return width - y, x
        case 180:
            return width - x, height - y
        case 270:
            return y, height - x
        case _:
            raise ValueError("Unsupported frame rotation")


def finite(value: float | None):
    return value if value is not None and isfinite(value) else None


@dataclass(frozen=True)
class LandmarkSchema:
    schema_id: str
    topology: tuple[Topology, ...]

    @classmethod
    def register(cls, topology: tuple[Topology, ...]):
        encoded = json.dumps([asdict(group) for group in topology], sort_keys=True).encode()
        return cls("mediapipe-native-v1-" + sha256(encoded).hexdigest()[:16], topology)

    def equivalent_body_mapping(self, other: "LandmarkSchema"):
        """Map exact BlazePose names; refuse mappings for other groups."""
        source = next(group for group in self.topology if group.group == "pose")
        target = next(group for group in other.topology if group.group == "pose")
        indices = {name: index for index, name in enumerate(target.landmark_names)}
        return {index: indices[name] for index, name in enumerate(source.landmark_names)
                if name in indices}
