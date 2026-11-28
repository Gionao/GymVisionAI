import math
import os
from pathlib import Path
import tempfile
import unittest

from ai.benchmark_pose import synthetic_frames
from ai.mediapipe_estimator import MediaPipeEstimator, registry
from ai.pose import BackendUnavailable, Frame, select_verified_device


class PoseContractTests(unittest.TestCase):
    def test_invalid_frame(self):
        with self.assertRaises(ValueError):
            Frame(2, 1, b"")
        with self.assertRaises(ValueError):
            Frame(0, 1, b"")

    def test_runtime_fallback_policy(self):
        self.assertEqual(select_verified_device("gpu", False, None), ("gpu", None))
        self.assertEqual(select_verified_device("gpu", True, "unavailable"),
                         ("cpu", "unavailable"))
        with self.assertRaises(BackendUnavailable):
            select_verified_device("gpu", False, "unavailable")

    def test_registry_and_profiles(self):
        entries = registry()
        self.assertEqual(len({entry["id"] for entry in entries}), len(entries))
        for entry in entries:
            if entry["status"] == "integrated":
                self.assertRegex(entry["sha256"], r"^[a-f0-9]{64}$")
        with self.assertRaises(ValueError):
            MediaPipeEstimator("mediapipe-pose-lite", None, "wholebody")
        with self.assertRaises(ValueError):
            MediaPipeEstimator("mediapipe-holistic", None, "high_detail")

    def test_unverified_delegate_is_rejected_before_initialization(self):
        estimator = MediaPipeEstimator("mediapipe-pose-lite", None, "body", "gpu")
        with self.assertRaises(BackendUnavailable):
            estimator.initialize()

    def test_model_with_wrong_digest_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "invalid.task"
            artifact.write_bytes(b"not the registered model")
            estimator = MediaPipeEstimator("mediapipe-pose-lite", artifact, "body")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                estimator.initialize()


class PoseSmokeTests(unittest.TestCase):
    def verify_model(self, model_id, profile, path=None):
        frames = synthetic_frames()
        estimator = MediaPipeEstimator(model_id, path, profile, "gpu", True)
        with self.assertRaises(RuntimeError):
            estimator.infer(frames["blank"])
        metadata = estimator.initialize()
        try:
            self.assertEqual(metadata.requested_device, "gpu")
            self.assertEqual(metadata.effective_device, "cpu")
            self.assertTrue(metadata.fallback_reason)
            topology = {group.group: group for group in estimator.schema()}
            for group in topology.values():
                self.assertTrue(group.connections)
                for a, b in group.connections:
                    self.assertTrue(0 <= a < len(group.landmark_names))
                    self.assertTrue(0 <= b < len(group.landmark_names))
            self.assertEqual(estimator.infer(frames["blank"]), ())
            groups = {group.name: group.points for group in estimator.infer(frames["illustration"])}
            self.assertEqual(len(groups["pose"]), 33)
            for group, points in groups.items():
                self.assertEqual(len(points), len(topology[group].landmark_names))
                for point in points:
                    self.assertTrue(math.isfinite(point.x) and math.isfinite(point.y))
                    if point.confidence is not None:
                        self.assertTrue(0 <= point.confidence <= 1)
            with self.assertRaises(RuntimeError):
                estimator.initialize()
        finally:
            estimator.release()
            estimator.release()
        with self.assertRaises(RuntimeError):
            estimator.schema()
        return topology, groups

    def test_lite_and_full(self):
        root = Path(os.environ.get("GYMVISION_POSE_MODELS", ".runtime/pose-models"))
        for kind in ("lite", "full"):
            with self.subTest(kind=kind):
                self.verify_model(f"mediapipe-pose-{kind}", "body",
                                  root / f"pose_landmarker_{kind}.task")

    def test_holistic_profiles(self):
        wholebody, _ = self.verify_model("mediapipe-holistic-legacy", "wholebody")
        high_detail, _ = self.verify_model("mediapipe-holistic-legacy", "high_detail")
        self.assertEqual(set(wholebody), {"pose", "left_hand", "right_hand"})
        self.assertEqual(len(high_detail["face"].landmark_names), 468)
