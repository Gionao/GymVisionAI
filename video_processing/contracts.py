"""Media-independent data exchanged by the video engine."""
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Literal


class VideoError(RuntimeError):
    """The input cannot be safely processed."""


class VideoCancelled(VideoError):
    """The caller cancelled the operation."""


class VideoLimitError(VideoError):
    """A configured input limit was exceeded."""


@dataclass(frozen=True)
class VideoLimits:
    max_bytes: int = 8 * 1024**3
    max_duration_us: int = 2 * 60 * 60 * 1_000_000
    max_width: int = 4096
    max_height: int = 4096
    max_pixels: int = 4096 * 2160

    def __post_init__(self):
        if min(self.max_bytes, self.max_duration_us, self.max_width,
               self.max_height, self.max_pixels) <= 0:
            raise ValueError("Video limits must be positive")

    def check_dimensions(self, width: int, height: int):
        if (width <= 0 or height <= 0 or width > self.max_width or height > self.max_height
                or width * height > self.max_pixels):
            raise VideoLimitError(f"Unsupported or excessive frame dimensions: {width}x{height}")

    def check_duration(self, duration: Fraction):
        if duration * 1_000_000 > self.max_duration_us:
            raise VideoLimitError("Video exceeds configured duration limit")


@dataclass(frozen=True)
class VideoMetadata:
    video_id: str
    source_id: str
    sha256: str
    size_bytes: int
    container: str
    codec: str
    stream_index: int
    width: int
    height: int
    rotation_ccw: int
    time_base: Fraction
    start_pts: int | None
    duration_us: int | None
    declared_frame_count: int | None
    average_rate: Fraction | None
    nominal_rate: Fraction | None
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class FrameTransform:
    source_width: int
    source_height: int
    rotation_ccw: int


@dataclass(frozen=True)
class VideoFrame:
    video_id: str
    source_id: str
    index: int
    pts: int
    time_base: Fraction
    timestamp_us: int
    duration: Fraction | None
    width: int
    height: int
    pixel_format: Literal["rgb24"]
    image: bytes
    transform: FrameTransform
    quality: Literal["decoded"] = "decoded"


@dataclass(frozen=True)
class VideoProgress:
    frames: int
    elapsed_us: int
    declared_duration_us: int | None


@dataclass(frozen=True)
class VideoSummary:
    frame_count: int
    first_timestamp_us: int
    last_timestamp_us: int
    cadence: Literal["uniform", "variable", "unknown"]
    warnings: tuple[str, ...]


Cancel = Callable[[], bool]
Progress = Callable[[VideoProgress], None]


def check_cancel(cancel: Cancel | None):
    if cancel is not None and cancel():
        raise VideoCancelled("Video processing cancelled")


def microseconds(seconds: Fraction) -> int:
    return round(seconds * 1_000_000)
