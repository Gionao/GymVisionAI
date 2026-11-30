"""Pose association and end-to-end verification with generated media."""
from dataclasses import replace
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import av
import cv2
import numpy as np
import pyarrow.parquet as pq
from PIL import Image

from ai.benchmark_pose import synthetic_frames
from ai.mediapipe_estimator import MediaPipeEstimator
from ai.pose import Landmark, LandmarkGroup, Topology
from video_processing.contracts import FrameTransform, VideoCancelled, VideoFrame
from video_processing.probe import VideoProbe
from video_processing.reader import VideoReader

from .geometry import LandmarkSchema, Region, original_pixels
from .overlay import OverlayOptions, render_overlay
from .pipeline import PosePipeline, landmark_rows
from .quality import QualityEngine
from .replay import snapshot
from .tracking import AthleteTracker, Box, TrackDecision


FFPROBE = os.environ.get("GYMVISION_FFPROBE", "ffprobe")
MODEL = Path(os.environ.get("GYMVISION_POSE_MODELS", ".runtime/pose-models"))
MODEL = MODEL / "pose_landmarker_lite.task"
PTS = (1000, 1100, 1250, 1350, 2000, 2100, 2200)


def make_video(path, duplicate=False):
    frames = synthetic_frames()
    illustration = np.frombuffer(frames["illustration"].rgb, np.uint8).reshape(480, 640, 3)
    shifted = cv2.warpAffine(illustration, np.float32([[1, 0, 6], [0, 1, 0]]), (640, 480),
                             borderMode=cv2.BORDER_REPLICATE)
    blank = np.frombuffer(frames["blank"].rgb, np.uint8).reshape(480, 640, 3)
    base = Fraction(1, 1000)
    with av.open(str(path), "w", options={"video_track_timescale": "1000"}) as output:
        stream = output.add_stream("libx264", rate=10)
        stream.width, stream.height, stream.pix_fmt = 1280 if duplicate else 640, 480, "yuv420p"
        stream.time_base = stream.codec_context.time_base = base
        stream.codec_context.max_b_frames = 0
        stream.options = {"tune": "zerolatency", "crf": "15"}
        images = (illustration, shifted, blank, illustration, illustration, illustration, illustration)
        for pixels, start, end in zip(images, PTS, (*PTS[1:], 2300), strict=True):
            if duplicate:
                pixels = np.concatenate((pixels, pixels), axis=1)
            frame = av.VideoFrame.from_ndarray(pixels, format="rgb24").reformat(format="yuv420p")
            frame.pts, frame.time_base = start, base
            packet, = stream.encode(frame)
            packet.duration = end - start
            output.mux(packet)
        if stream.encode(None):
            raise AssertionError("Fixture encoder delayed frames")


class PoseTrackingTests(unittest.TestCase):
    def test_loss_recovery_ambiguity_and_manual_reset(self):
        tracker = AthleteTracker(500_000)
        box = Box(0.35, 0.25, 0.65, 0.75)
        first = tracker.update(100_000, 1, box)
        self.assertEqual(first.event, "acquired")
        self.assertEqual(tracker.update(200_000, 0, None).state, "lost")
        recovered = tracker.update(300_000, 1, box)
        self.assertEqual((recovered.event, recovered.track_id), ("recovered", first.track_id))
        self.assertEqual(tracker.update(400_000, 2, None).event, "multiple_candidates")
        self.assertFalse(tracker.update(500_000, 1, box).accepted)
        tracker.reset()
        new = tracker.update(600_000, 1, box)
        self.assertNotEqual(new.track_id, first.track_id)
        self.assertEqual(tracker.update(1_200_000, 1, box).event, "continuity_gap")
        tracker.reset()
        tracker.update(0, 1, Box(0.05, 0.3, 0.20, 0.7))
        self.assertEqual(tracker.update(10_000, 1, Box(0.8, 0.3, 0.95, 0.7)).event,
                         "possible_subject_change")
        tracker.reset()
        self.assertEqual(tracker.update(0, 1, box, disagreement=True).state, "suspended")

    def test_coordinate_and_schema_mapping_and_missing_points(self):
        self.assertEqual(original_pixels(20, 30, FrameTransform(100, 80, 0)), (20, 30))
        self.assertEqual(original_pixels(20, 30, FrameTransform(100, 80, 90)), (70, 20))
        self.assertEqual(original_pixels(20, 30, FrameTransform(100, 80, 180)), (80, 50))
        self.assertEqual(original_pixels(20, 30, FrameTransform(100, 80, 270)), (30, 60))
        schema = LandmarkSchema.register((Topology("pose", ("nose", "left_hip"), ((0, 1),)),
                                          Topology("face", ("face_0",), ())))
        other = LandmarkSchema.register((Topology("pose", ("left_hip", "right_hip"), ()),))
        self.assertEqual(schema.equivalent_body_mapping(other), {1: 0})
        self.assertNotEqual(schema.schema_id, other.schema_id)
        frame = VideoFrame("video", "source", 0, 0, Fraction(1, 1000), 0, None,
                           80, 100, "rgb24", b"", FrameTransform(100, 80, 90))
        roi = Region(0.25, 0.20, 0.75, 0.80)
        detections = (LandmarkGroup("pose", (Landmark(0.5, 0.25, -0.2, 0.9, None),
                                            Landmark(float("nan"), 0.2, None, None, None))),)
        accepted = TrackDecision("track", "tracking", "acquired", True)
        rows = landmark_rows(detections, schema, accepted, roi.bounds(frame), frame)
        self.assertEqual([point["state"] for point in rows], ["observed", "unknown", "missing"])
        point = rows[0]
        self.assertEqual((point["original_x"], point["original_y"]), (65.0, 40.0))
        self.assertEqual((point["x"], point["y"], point["z"]), (0.5, 0.35, -0.2))
        withheld = landmark_rows(detections, schema, TrackDecision("track", "suspended", "doubt", False),
                                 roi.bounds(frame), frame)
        self.assertTrue(all(point["x"] is None and point["state"] == "unknown" for point in withheld))

    def test_quality_provenance_and_overlay_switches(self):
        engine = QualityEngine()
        image = np.zeros((100, 100, 3), np.uint8)
        accepted = TrackDecision("track", "tracking", "continued", True)
        base = {"group": "pose", "state": "observed", "visibility": 0.9, "presence": None,
                "smoothed_x": None, "smoothed_y": None}
        left = dict(base, name="left_shoulder", index=0, x=0.25, y=0.5)
        right = dict(base, name="right_shoulder", index=1, x=0.75, y=0.5)
        first = engine.assess(image, [left, right, dict(left, x=-0.1, visibility=0.1)], 0, accepted)
        self.assertIn(("low_native_score", "observed"), {(s.code, s.provenance) for s in first})
        self.assertIn(("possible_occlusion", "heuristic"), {(s.code, s.provenance) for s in first})
        self.assertIn(("possible_clipping", "heuristic"), {(s.code, s.provenance) for s in first})
        self.assertIn(("possible_blur", "heuristic"), {(s.code, s.provenance) for s in first})
        swapped = engine.assess(image, [dict(left, x=0.75), dict(right, x=0.25)], 100_000, accepted)
        self.assertIn("possible_left_right_swap", {s.code for s in swapped})
        jitter = engine.assess(image, [left, right], 200_000, accepted)
        self.assertIn("possible_jitter", {s.code for s in jitter})
        row = {"landmarks": [left, right], "bbox": None, "track_id": None}
        topology = (Topology("pose", ("left_shoulder", "right_shoulder"), ((0, 1),)),)
        off = OverlayOptions(skeleton=False, points=False, bbox=False, track_id=False)
        self.assertEqual(render_overlay(image, row, topology, off), image.tobytes())
        self.assertNotEqual(render_overlay(image, row, topology, replace(off, skeleton=True)),
                            image.tobytes())


class PosePipelineSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.source = cls.root / "input.mov"
        make_video(cls.source)

    def reader(self):
        return VideoReader(self.source, probe=VideoProbe(ffprobe=FFPROBE))

    def test_real_pose_parquet_and_synchronized_overlay(self):
        estimator = MediaPipeEstimator("mediapipe-pose-lite", MODEL, "body", max_poses=2)
        pipeline = PosePipeline(estimator, estimator.infer_candidates, smoothing_alpha=0.4)
        output = self.root / "bundle"
        reader = self.reader()
        mapping = pipeline.run(reader, output, reset_frames=frozenset({6}), max_edge=320)
        table = pq.read_table(output / "landmarks.parquet")
        rows = table.to_pylist()
        self.assertEqual([row["source_pts"] for row in rows], list(PTS))
        self.assertEqual([row["overlay_pts"] for row in rows], [pts - PTS[0] for pts in PTS])
        self.assertEqual([row["track_state"] for row in rows],
                         ["tracking", "tracking", "lost", "tracking", "suspended", "suspended", "tracking"])
        self.assertEqual(rows[1]["track_id"], rows[3]["track_id"])
        self.assertNotEqual(rows[3]["track_id"], rows[6]["track_id"])
        self.assertTrue(rows[6]["manual_reset"])
        self.assertTrue(all(p["state"] == "missing" and p["x"] is None for p in rows[2]["landmarks"]))
        self.assertTrue(all(p["state"] == "unknown" and p["x"] is None for p in rows[4]["landmarks"]))
        self.assertEqual(len(rows[0]["landmarks"]), 33)
        self.assertTrue(any(p["x"] != p["smoothed_x"] for p in rows[1]["landmarks"]))
        self.assertEqual((mapping.proxy_width, mapping.proxy_height, mapping.frame_count), (320, 240, 7))
        for name in ("clean.mp4", "overlay.mp4"):
            with av.open(str(output / name)) as video:
                decoded = [f.pts * f.time_base for f in video.decode(video=0)]
            self.assertEqual(decoded, [Fraction(p - PTS[0], 1000) for p in PTS])
        info = json.loads(table.schema.metadata[b"gymvision.pose"])
        self.assertEqual(info["model"]["effective_device"], "cpu")
        self.assertEqual(rows[0]["schema_id"], info["schema"]["schema_id"])
        self.assertEqual(json.loads((output / "mapping.json").read_text())["mapping"]["source_origin"], "1")

    def test_rotated_exact_snapshot_matches_reader(self):
        rotated = self.root / "rotated-replay.mov"
        subprocess.run(["ffmpeg", "-v", "error", "-display_rotation", "90", "-i",
                        str(self.source), "-c", "copy", str(rotated)], check=True)
        reader = VideoReader(rotated, probe=VideoProbe(ffprobe=FFPROBE))
        frame = list(reader.frames())[1]
        self.assertEqual(reader.metadata.rotation_ccw, 90)
        still = self.root / "rotated-replay.png"
        snapshot(rotated, frame.pts * frame.time_base, still, reader.metadata.stream_index, 90)
        with Image.open(still) as image:
            self.assertEqual(image.size, (frame.width, frame.height))
            self.assertEqual(image.tobytes(), frame.image)

    def test_holistic_scout_and_cancellation(self):
        estimator = MediaPipeEstimator("mediapipe-holistic-legacy", None, "high_detail")
        scout = MediaPipeEstimator("mediapipe-pose-lite", MODEL, "body", max_poses=2)
        pipeline = PosePipeline(estimator, scout.infer_candidates, scout=scout)
        output = self.root / "holistic"
        pipeline.run(self.reader(), output, max_edge=320)
        rows = pq.read_table(output / "landmarks.parquet").to_pylist()
        self.assertEqual(rows[0]["track_state"], "tracking")
        self.assertEqual(len(rows[0]["landmarks"]), 543)
        self.assertEqual(sum(p["group"] == "face" and p["state"] == "observed"
                             for p in rows[0]["landmarks"]), 468)
        cancelled = self.root / "cancelled"
        stop = False

        def progress(update):
            nonlocal stop
            stop = update.frames >= 3

        with self.assertRaises(VideoCancelled):
            pipeline.run(self.reader(), cancelled, max_edge=320, cancel=lambda: stop, progress=progress)
        self.assertFalse(cancelled.exists())
        self.assertFalse(list(self.root.glob(".gymvision-pose-*")))

    def test_two_detected_subjects_suspend_and_manual_roi_selects_one(self):
        source = self.root / "two-subjects.mov"
        make_video(source, duplicate=True)
        estimator = MediaPipeEstimator("mediapipe-pose-lite", MODEL, "body", max_poses=2)
        for name, roi, count, state in (
                ("ambiguous", Region(), 2, "suspended"),
                ("selected", Region(0, 0, 0.5, 1), 1, "tracking")):
            with self.subTest(name=name):
                reader = VideoReader(source, probe=VideoProbe(ffprobe=FFPROBE))
                output = self.root / name
                PosePipeline(estimator, estimator.infer_candidates, roi=roi).run(
                    reader, output, max_edge=320)
                rows = pq.read_table(output / "landmarks.parquet").to_pylist()
                first = rows[0]
                self.assertEqual((first["candidate_count"], first["track_state"]), (count, state))
                if state == "tracking":
                    self.assertLess(first["bbox"]["right"], 0.5)
                else:
                    self.assertIsNone(first["track_id"])
                    self.assertTrue(all(p["state"] == "unknown" for p in first["landmarks"]))
