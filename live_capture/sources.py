"""Bounded reads for live capture adapters."""
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from time import perf_counter


@dataclass(frozen=True)
class Image:
    width: int
    height: int
    rgb: bytes


class VideoSource:
    def open(self):
        raise NotImplementedError

    def start(self):
        self.open()

    def read(self, timeout: float) -> Image:
        raise NotImplementedError

    def stop(self):
        self.close()

    def status(self):
        return {"active": self.active}

    def capabilities(self):
        return {}


class SyntheticSource(VideoSource):
    def __init__(self, width=160, height=120, fps=30):
        if not (2 <= width <= 1920 and 2 <= height <= 1080 and 0 < fps <= 120):
            raise ValueError("Invalid synthetic mode")
        self.width, self.height, self.fps = width, height, fps
        self.closed = Event()
        self.closed.set()

    @property
    def active(self):
        return not self.closed.is_set()

    def open(self):
        self.closed.clear()
        self.due = perf_counter()
        self.index = 0

    def close(self):
        self.closed.set()

    def capabilities(self):
        return {"width": self.width, "height": self.height, "fps": self.fps}

    def read(self, timeout):
        delay = max(0, self.due - perf_counter())
        if self.closed.wait(min(timeout, delay)):
            raise EOFError
        if delay > timeout:
            raise TimeoutError
        self.due = max(self.due, perf_counter()) + 1 / self.fps
        self.index += 1
        rgb = bytes((self.index % 256, 32, 96)) * (self.width * self.height)
        return Image(self.width, self.height, rgb)


class FileSource(VideoSource):
    def __init__(self, path: Path):
        self.path = path
        self.frames = None
        self.closed = Event()
        self.closed.set()

    @property
    def active(self):
        return not self.closed.is_set()

    def open(self):
        from os import getenv
        from video_processing.probe import VideoProbe
        from video_processing.reader import VideoReader

        self.reader = VideoReader(self.path, probe=VideoProbe(ffprobe=getenv("GYMVISION_FFPROBE", "ffprobe")))
        self.frames = self.reader.frames(cancel=self.closed.is_set)
        self.closed.clear()
        self.origin = None
        self.first_pts = None
        self.pending = None

    def capabilities(self):
        if self.frames is None:
            return {}
        meta = self.reader.metadata
        return {"width": meta.width, "height": meta.height,
                "fps": float(meta.average_rate) if meta.average_rate else None}

    def close(self):
        self.closed.set()
        if self.frames is not None:
            self.frames.close()
            self.frames = None

    def read(self, timeout):
        if not self.active:
            raise EOFError
        if self.pending is None:
            self.pending = next(self.frames, None)
            if self.pending is None:
                raise EOFError
        frame = self.pending
        if self.first_pts is None:
            self.first_pts = frame.timestamp_us
            self.origin = perf_counter()
        delay = max(0, self.origin + (frame.timestamp_us - self.first_pts) / 1_000_000 - perf_counter())
        if self.closed.wait(min(timeout, delay)):
            raise EOFError
        if delay > timeout:
            raise TimeoutError
        self.pending = None
        return Image(frame.width, frame.height, frame.image)
