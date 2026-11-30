"""Original RGB frames encoded as MP4 with a separate monotonic timeline."""
from fractions import Fraction
import json
from pathlib import Path
from tempfile import mkdtemp

import av
import numpy as np

BASE = Fraction(1, 1_000_000)


class Recording:
    def __init__(self, destination: Path):
        self.destination = destination
        self.staging = Path(mkdtemp(prefix=".capture-", dir=destination.parent))
        self.output = self.timeline = self.stream = None
        self.previous_pts = -1
        self.origin = None

    def __call__(self, frame):
        image = frame.image
        pixels = np.frombuffer(image.rgb, np.uint8).reshape(image.height, image.width, 3)
        if self.origin is None:
            self.origin = frame.monotonic_ns
            self.size = image.width, image.height
            self.output = av.open(str(self.staging / "original.mp4"), "w", format="mp4",
                                  options={"video_track_timescale": str(BASE.denominator)})
            self.stream = self.output.add_stream("libx264", rate=30)
            self.stream.width, self.stream.height = image.width, image.height
            self.stream.pix_fmt = "yuv420p" if image.width % 2 == image.height % 2 == 0 else "yuv444p"
            self.stream.time_base = self.stream.codec_context.time_base = BASE
            self.stream.codec_context.max_b_frames = 0
            self.stream.options = {"preset": "veryfast", "tune": "zerolatency"}
            self.timeline = (self.staging / "timeline.jsonl").open("w", encoding="utf-8")
        if self.size != (image.width, image.height):
            raise ValueError("Recording dimensions changed")
        video = av.VideoFrame.from_ndarray(pixels, format="rgb24")
        video.pts = max(self.previous_pts + 1, (frame.monotonic_ns - self.origin) // 1000)
        video.time_base = BASE
        for packet in self.stream.encode(video):
            self.output.mux(packet)
        self.timeline.write(json.dumps({"source_id": frame.source_id, "camera_id": frame.camera_id,
                                        "frame": frame.index, "monotonic_ns": frame.monotonic_ns,
                                        "pts_us": video.pts}) + "\n")
        self.previous_pts = video.pts

    def finish(self, state):
        if self.output is None:
            self.staging.rmdir()
            return
        try:
            for packet in self.stream.encode():
                self.output.mux(packet)
        finally:
            try:
                self.output.close()
            finally:
                if self.timeline is not None:
                    self.timeline.close()
        if self.previous_pts >= 0:
            (self.staging / "status.json").write_text(json.dumps({"state": state}), encoding="utf-8")
            self.staging.rename(self.destination)
