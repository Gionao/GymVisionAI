"""Decode one local video stream in presentation order."""
from fractions import Fraction
import logging
import os
from pathlib import Path

import av
import numpy as np

from .contracts import (Cancel, FrameTransform, Progress, VideoError, VideoFrame, VideoProgress,
                        VideoSummary, check_cancel, microseconds)
from .probe import VideoProbe, file_identity

LOGGER = logging.getLogger(__name__)


class FrameNormalizer:
    def normalize(self, frame: av.VideoFrame, rotation_ccw: int) -> bytes:
        if rotation_ccw not in (0, 90, 180, 270):
            raise VideoError("Unsupported frame orientation")
        rgb = frame.to_ndarray(format="rgb24")
        return np.rot90(rgb, rotation_ccw // 90).tobytes()


class VideoReader:
    def __init__(self, path: Path, probe: VideoProbe | None = None,
                 source_id: str | None = None, cancel: Cancel | None = None):
        self.probe = probe if probe is not None else VideoProbe()
        self.source = self.probe.inspect(path, source_id, cancel)
        self.normalizer = FrameNormalizer()
        self.summary: VideoSummary | None = None
        self._active = False

    @property
    def metadata(self):
        return self.source.metadata

    def frames(self, cancel: Cancel | None = None, progress: Progress | None = None):
        if self._active:
            raise VideoError("This reader already has an active iterator")
        self._active = True
        self.summary = None
        try:
            yield from self._decode(cancel, progress)
        except (OSError, av.FFmpegError) as error:
            raise VideoError(f"Video decoding failed: {error}") from error
        finally:
            self._active = False

    def _decode(self, cancel, progress):
        check_cancel(cancel)
        metadata = self.metadata
        limits = self.probe.limits
        first = previous = first_delta = None
        variable = False
        count = 0
        with self.source.path.open("rb") as original:
            if file_identity(os.fstat(original.fileno())) != self.source.identity:
                raise VideoError("Source changed after inspection")
            with av.open(original, mode="r", format="mov",
                         options={"enable_drefs": "0"}) as container:
                stream = container.streams[metadata.stream_index]
                if stream.type != "video" or stream.codec_context.name != metadata.codec:
                    raise VideoError("Decoder stream does not match inspected metadata")
                stream.codec_context.options = {"err_detect": "explode",
                                                "max_pixels": str(limits.max_pixels)}
                for packet in container.demux(stream):
                    check_cancel(cancel)
                    if packet.is_corrupt:
                        raise VideoError(f"Corrupt packet at frame index {count}")
                    for decoded in packet.decode():
                        check_cancel(cancel)
                        if decoded.is_corrupt:
                            raise VideoError(f"Corrupt decoded frame {count}")
                        if decoded.pts is None or decoded.time_base is None:
                            raise VideoError(f"Missing presentation timestamp at frame {count}")
                        limits.check_dimensions(decoded.width, decoded.height)
                        if (decoded.width, decoded.height) != (metadata.width, metadata.height):
                            raise VideoError(f"Frame dimensions changed at frame {count}")
                        base = Fraction(decoded.time_base)
                        if base <= 0:
                            raise VideoError("Invalid decoded time base")
                        timestamp = decoded.pts * base
                        if previous is not None:
                            delta = timestamp - previous
                            if delta <= 0:
                                raise VideoError(f"Non-increasing presentation timestamp at frame {count}")
                            if first_delta is None:
                                first_delta = delta
                            elif delta != first_delta:
                                variable = True
                        if first is None:
                            first = timestamp
                        previous = timestamp
                        elapsed = timestamp - first
                        ticks = decoded.duration
                        duration = ticks * base if ticks and ticks > 0 else None
                        limits.check_duration(elapsed + (duration or 0))
                        rotation = metadata.rotation_ccw
                        width, height = decoded.width, decoded.height
                        if rotation in (90, 270):
                            width, height = height, width
                        frame = VideoFrame(metadata.video_id, metadata.source_id, count, decoded.pts,
                                           base, microseconds(timestamp), duration, width, height,
                                           "rgb24", self.normalizer.normalize(decoded, rotation),
                                           FrameTransform(decoded.width, decoded.height, rotation))
                        count += 1
                        if progress is not None:
                            progress(VideoProgress(count, microseconds(elapsed), metadata.duration_us))
                        check_cancel(cancel)
                        yield frame
            if (file_identity(os.fstat(original.fileno())) != self.source.identity
                    or file_identity(self.source.path.stat()) != self.source.identity):
                raise VideoError("Source changed during decoding")
        if first is None:
            raise VideoError("No video frames decoded")
        warnings = list(metadata.warnings)
        if metadata.declared_frame_count is not None and count != metadata.declared_frame_count:
            warnings.append("decoded_frame_count_differs_from_container")
            LOGGER.warning("Decoded %d frames; container declared %d", count,
                           metadata.declared_frame_count)
        cadence = "unknown" if first_delta is None else ("variable" if variable else "uniform")
        self.summary = VideoSummary(count, microseconds(first), microseconds(previous), cadence,
                                    tuple(warnings))
        LOGGER.info("Decoded %d frames with %s PTS cadence", count, cadence)
