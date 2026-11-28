"""Write a browser-oriented MP4 proxy with an explicit mapping to source PTS."""
from contextlib import closing
from dataclasses import dataclass
from fractions import Fraction
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

import av
import numpy as np

from .contracts import Cancel, Progress, VideoError, VideoFrame, check_cancel
from .reader import VideoReader

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProxyMapping:
    video_id: str
    frame_count: int
    source_origin: Fraction
    proxy_time_base: Fraction
    rotation_ccw: int
    oriented_width: int
    oriented_height: int
    proxy_width: int
    proxy_height: int
    last_duration_from_previous_interval: bool

    @property
    def scale_x(self):
        return Fraction(self.proxy_width, self.oriented_width)

    @property
    def scale_y(self):
        return Fraction(self.proxy_height, self.oriented_height)


def _ticks(value: Fraction, base: Fraction) -> int:
    ticks = value / base
    if ticks.denominator != 1:
        raise VideoError("Source timestamp cannot be represented exactly in the proxy time base")
    return ticks.numerator


class VideoWriter:
    def write_proxy(self, reader: VideoReader, destination: Path, max_edge: int = 1280,
                    cancel: Cancel | None = None, progress: Progress | None = None,
                    render: Callable[[VideoFrame], bytes] | None = None) -> ProxyMapping:
        check_cancel(cancel)
        destination = Path(destination).resolve()
        if destination.suffix.lower() != ".mp4":
            raise VideoError("Proxy destination must have an MP4 extension")
        if destination.exists():
            raise VideoError("Proxy destination already exists")
        if max_edge < 2:
            raise ValueError("Proxy maximum edge must be at least 2")
        try:
            with TemporaryDirectory(prefix=".gymvision-proxy-", dir=destination.parent) as staging:
                temporary = Path(staging) / "proxy.mp4"
                with closing(reader.frames(cancel, progress)) as frames:
                    first = next(frames)
                    mapping = self._encode(reader, first, frames, temporary, max_edge, cancel, render)
                check_cancel(cancel)
                # A same-volume hard link publishes a complete file without overwriting a concurrent result.
                os.link(temporary, destination)
        except (OSError, av.FFmpegError) as error:
            raise VideoError(f"Proxy could not be written: {error}") from error
        LOGGER.info("Wrote proxy frames=%d size=%dx%d", mapping.frame_count,
                    mapping.proxy_width, mapping.proxy_height)
        return mapping

    def _encode(self, reader, first, frames, path, max_edge, cancel, render):
        origin = first.pts * first.time_base
        denominator = reader.metadata.time_base.denominator
        if denominator > 2_147_483_647:
            raise VideoError("Source time base is outside the MP4 timescale range")
        base = Fraction(1, denominator)
        scale = min(Fraction(1), Fraction(max_edge, max(first.width, first.height)))
        width = max(2, int(first.width * scale) // 2 * 2)
        height = max(2, int(first.height * scale) // 2 * 2)
        options = {"movflags": "+faststart", "video_track_timescale": str(denominator),
                   "movie_timescale": str(denominator)}
        with av.open(str(path), "w", format="mp4", options=options) as output:
            stream = output.add_stream("libx264", rate=reader.metadata.average_rate or 30)
            stream.width, stream.height, stream.pix_fmt = width, height, "yuv420p"
            stream.time_base = stream.codec_context.time_base = base
            stream.codec_context.max_b_frames = 0
            stream.options = {"preset": "veryfast", "tune": "zerolatency", "crf": "23"}
            output.start_encoding()
            if stream.time_base != base:
                raise VideoError("MP4 muxer changed the requested proxy time base")
            pending = first
            delta = None
            for frame in frames:
                delta = frame.pts * frame.time_base - pending.pts * pending.time_base
                self._write_frame(output, stream, pending, origin, delta, base, cancel, render)
                pending = frame
            duration = pending.duration or delta
            if duration is None:
                raise VideoError("Last frame duration is unavailable")
            reader.probe.limits.check_duration(pending.pts * pending.time_base - origin + duration)
            self._write_frame(output, stream, pending, origin, duration, base, cancel, render)
            if stream.encode(None):
                raise VideoError("Proxy encoder unexpectedly delayed frames")
        return ProxyMapping(first.video_id, pending.index + 1, origin, base,
                            first.transform.rotation_ccw, first.width, first.height, width, height,
                            pending.duration is None)

    @staticmethod
    def _write_frame(output, stream, frame, origin, duration, base, cancel, render):
        check_cancel(cancel)
        image = frame.image if render is None else render(frame)
        if len(image) != frame.height * frame.width * 3:
            raise VideoError("Proxy renderer did not return packed RGB24 with the source dimensions")
        check_cancel(cancel)
        pixels = np.frombuffer(image, np.uint8).reshape(frame.height, frame.width, 3)
        encoded = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(
            width=stream.width, height=stream.height, format="yuv420p")
        encoded.pts = _ticks(frame.pts * frame.time_base - origin, base)
        encoded.time_base = base
        packets = stream.encode(encoded)
        if len(packets) != 1 or packets[0].pts != encoded.pts or packets[0].time_base != base:
            raise VideoError("Proxy encoder could not preserve presentation timestamp")
        packets[0].duration = _ticks(duration, base)
        output.mux(packets[0])
