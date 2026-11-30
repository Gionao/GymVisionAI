"""Reuse Step 04 tracking and pose overlay on sampled live frames."""
from fractions import Fraction
import json

from ai.mediapipe_estimator import MediaPipeEstimator
from pose_tracking.geometry import LandmarkSchema, Region
from pose_tracking.overlay import render_overlay
from pose_tracking.pipeline import PosePipeline
from video_processing.contracts import FrameTransform, VideoFrame

from .sources import Image


class LivePose:
    def __init__(self, model_path, roi, coordinates):
        self.estimator = MediaPipeEstimator("mediapipe-pose-lite", model_path, "body", "cpu", max_poses=2)
        self.pipeline = PosePipeline(self.estimator, self.estimator.infer_candidates, roi=Region(*roi))
        self.schema = None
        self.coordinates = coordinates

    def __call__(self, frame):
        if self.schema is None:
            self.estimator.initialize()
            self.schema = LandmarkSchema.register(self.estimator.schema())
        image = frame.image
        timestamp = frame.monotonic_ns // 1000
        video = VideoFrame(frame.source_id, frame.source_id, frame.index, timestamp,
                           Fraction(1, 1_000_000), timestamp, None, image.width, image.height,
                           "rgb24", image.rgb, FrameTransform(image.width, image.height, 0))
        row, pixels = self.pipeline._process(video, self.schema, self.schema, frozenset())
        row["camera_id"] = frame.camera_id
        row["model_id"] = "mediapipe-pose-lite"
        with self.coordinates.open("a", encoding="utf-8") as output:
            output.write(json.dumps(row, allow_nan=False) + "\n")
        return Image(image.width, image.height,
                     render_overlay(pixels, row, self.schema.topology, self.pipeline.overlay))

    def finish(self, state):
        self.estimator.release()
