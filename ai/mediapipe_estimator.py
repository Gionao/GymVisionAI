"""MediaPipe Tasks adapters for the verified Windows CPU backend."""
from hashlib import file_digest, sha256
import json
from pathlib import Path

from .pose import (Device, Frame, Landmark, LandmarkGroup, ModelMetadata,
                   Profile, Topology, select_verified_device)

REGISTRY = Path(__file__).with_name("model_registry.json")


def registry():
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


class MediaPipeEstimator:
    def __init__(self, model_id: str, model_path: Path | None, profile: Profile,
                 requested_device: Device = "cpu", allow_cpu_fallback: bool = False,
                 max_poses: int = 1):
        self._entry = next((entry for entry in registry() if entry["id"] == model_id), None)
        if (self._entry is None or self._entry["status"] != "integrated"
                or profile not in self._entry.get("profiles", [])):
            raise ValueError(f"Unsupported model and profile: {model_id}/{profile}")
        self._path = model_path
        if max_poses < 1 or (max_poses != 1 and self._entry["format"] != "blazepose-33"):
            raise ValueError("Multiple candidates require Pose Landmarker Tasks")
        self._max_poses = max_poses
        self._profile = profile
        self._requested = requested_device
        self._allow_fallback = allow_cpu_fallback
        self._task = None
        self._topology: tuple[Topology, ...] = ()

    def initialize(self) -> ModelMetadata:
        if self._task is not None:
            raise RuntimeError("Estimator is already initialized")
        device, reason = select_verified_device(
            self._requested, self._allow_fallback,
            "MediaPipe GPU inference is not verified for this Windows adapter",
        )

        import mediapipe as mp

        pose = mp.solutions.pose
        topology = [Topology("pose", tuple(point.name.lower() for point in pose.PoseLandmark),
                             tuple(sorted(pose.POSE_CONNECTIONS)))]
        if self._entry["format"] == "blazepose-33":
            from mediapipe.tasks.python import BaseOptions, vision

            if self._path is None:
                raise ValueError("Pose Tasks requires a local model path")
            model = self._path.read_bytes()
            if sha256(model).hexdigest() != self._entry["sha256"]:
                raise ValueError("Model SHA-256 does not match registry")
            options = BaseOptions(model_asset_buffer=model, delegate=BaseOptions.Delegate.CPU)
            task = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=options, running_mode=vision.RunningMode.IMAGE, num_poses=self._max_poses))
        else:
            if self._path is not None:
                raise ValueError("Holistic uses the verified assets bundled in the wheel")
            if mp.__version__ != self._entry["version"]:
                raise ValueError("Holistic requires the registered MediaPipe version")
            modules = Path(mp.__file__).parent / "modules"
            for relative_path, expected in self._entry["assets"].items():
                with (modules / relative_path).open("rb") as handle:
                    if file_digest(handle, "sha256").hexdigest() != expected:
                        raise ValueError(f"Unexpected bundled asset SHA-256: {relative_path}")
            hands = mp.solutions.hands
            for group in ("left_hand", "right_hand"):
                topology.append(Topology(group, tuple(point.name.lower() for point in hands.HandLandmark),
                                         tuple(sorted(hands.HAND_CONNECTIONS))))
            if self._profile == "high_detail":
                topology.append(Topology("face", tuple(f"face_{i}" for i in range(468)),
                                         tuple(sorted(mp.solutions.face_mesh.FACEMESH_TESSELATION))))
            task = mp.solutions.holistic.Holistic(static_image_mode=True, model_complexity=1,
                                                  refine_face_landmarks=False)
        self._task, self._topology = task, tuple(topology)
        return ModelMetadata(self._entry["id"], self._entry["version"], self._profile, "mediapipe",
                             mp.__version__, self._requested, device, reason)

    def schema(self) -> tuple[Topology, ...]:
        if self._task is None:
            raise RuntimeError("Initialize the estimator before reading its schema")
        return self._topology

    def infer(self, frame: Frame) -> tuple[LandmarkGroup, ...]:
        detections = self.infer_candidates(frame)
        return detections[0] if detections else ()

    def infer_candidates(self, frame: Frame) -> tuple[tuple[LandmarkGroup, ...], ...]:
        if self._task is None:
            raise RuntimeError("Initialize the estimator before inference")

        import mediapipe as mp
        import numpy as np

        pixels = np.frombuffer(frame.rgb, dtype=np.uint8).reshape(frame.height, frame.width, 3)
        if self._entry["format"] == "blazepose-33":
            result = self._task.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=pixels))
            return tuple(self._convert({"pose": points}) for points in result.pose_landmarks)
        else:
            result = self._task.process(pixels)
            groups = {}
            for topology in self._topology:
                group = getattr(result, f"{topology.group}_landmarks")
                groups[topology.group] = group.landmark if group is not None else []
            converted = self._convert(groups)
            return (converted,) if converted else ()

    def _convert(self, groups):
        output = []
        for topology in self._topology:
            points = groups[topology.group]
            if not points:
                continue
            if len(points) != len(topology.landmark_names):
                raise RuntimeError(f"Unexpected landmark count for {topology.group}: {len(points)}")
            output.append(LandmarkGroup(topology.group, tuple(
                Landmark(point.x, point.y, point.z,
                         self._score(point, "visibility") if topology.group == "pose" else None,
                         self._score(point, "presence") if topology.group == "pose" else None)
                for point in points)))
        return tuple(output)

    @staticmethod
    def _score(point, name):
        if hasattr(point, "HasField") and not point.HasField(name):
            return None
        return getattr(point, name)

    def release(self) -> None:
        if self._task is not None:
            task, self._task = self._task, None
            self._topology = ()
            task.close()
