"""Associate and export poses on precisely the frames encoded by VideoWriter."""
from dataclasses import asdict
from fractions import Fraction
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable

import numpy as np

from ai.pose import Frame, LandmarkGroup, PoseEstimator
from video_processing.contracts import Cancel, Progress, VideoError, VideoFrame, check_cancel
from video_processing.reader import VideoReader
from video_processing.writer import VideoWriter

from .export import ParquetFrames
from .geometry import LandmarkSchema, Region, finite, original_pixels
from .overlay import OverlayOptions, render_overlay
from .quality import QualityEngine
from .tracking import AthleteTracker, Box, consistent


def reliable_box(candidate, schema, region, frame):
    pose = next((group for group in candidate if group.name == "pose"), None)
    topology = next(group for group in schema.topology if group.group == "pose")
    if pose is None:
        return None
    left, top, right, bottom = region
    reliable = {}
    for name, point in zip(topology.landmark_names, pose.points, strict=True):
        if not all(finite(value) is not None for value in (point.x, point.y)):
            continue
        scores = [value for value in (finite(point.confidence), finite(point.presence))
                  if value is not None]
        if scores and min(scores) < 0.5:
            continue
        if name.startswith(("left_", "right_")) and name.split("_", 1)[-1] in {
                "shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "foot_index"}:
            reliable[name] = ((left + point.x * (right - left)) / frame.width,
                              (top + point.y * (bottom - top)) / frame.height)
    core = {"left_shoulder", "right_shoulder", "left_hip", "right_hip"}
    if len(reliable.keys() & core) < 3:
        return None
    xs, ys = zip(*reliable.values())
    box = Box(min(xs), min(ys), max(xs), max(ys))
    center = box.center
    if (box.diagonal >= 0.025 and left / frame.width <= center[0] <= right / frame.width
            and top / frame.height <= center[1] <= bottom / frame.height):
        return box
    return None


def landmark_rows(groups, schema, decision, region, frame):
    detections = {group.name: group.points for group in groups} if decision.accepted else {}
    left, top, right, bottom = region
    rows = []
    for group in schema.topology:
        points = detections.get(group.group)
        for index, name in enumerate(group.landmark_names):
            point = points[index] if points else None
            available = point is not None and finite(point.x) is not None and finite(point.y) is not None
            x = y = z = ox = oy = visibility = presence = None
            if available:
                px = left + point.x * (right - left)
                py = top + point.y * (bottom - top)
                x, y = px / frame.width, py / frame.height
                ox, oy = original_pixels(px, py, frame.transform)
                z, visibility, presence = (finite(point.z), finite(point.confidence),
                                           finite(point.presence))
                state, provenance = "observed", "model"
            elif point is not None:
                state, provenance = "unknown", "invalid_model_coordinate"
            elif decision.state == "suspended":
                state, provenance = "unknown", "tracker_withheld"
            else:
                state, provenance = "missing", "model_group_absent" if decision.accepted else "no_reliable_pose"
            rows.append({"group": group.group, "index": index, "name": name,
                         "state": state, "provenance": provenance,
                         "x": x, "y": y, "z": z, "original_x": ox, "original_y": oy,
                         "visibility": visibility, "presence": presence,
                         "smoothed_x": None, "smoothed_y": None})
    return rows


class PosePipeline:
    def __init__(self, estimator: PoseEstimator,
                 detect_candidates: Callable[[Frame], tuple[tuple[LandmarkGroup, ...], ...]],
                 *, scout: PoseEstimator | None = None, roi: Region = Region(),
                 max_gap_us: int = 500_000, smoothing_alpha: float | None = None,
                 overlay: OverlayOptions = OverlayOptions()):
        if smoothing_alpha is not None and not 0 < smoothing_alpha <= 1:
            raise ValueError("Smoothing alpha must be greater than zero and at most one")
        self.estimator, self.detect_candidates, self.scout = estimator, detect_candidates, scout
        self.roi, self.overlay, self.smoothing_alpha = roi, overlay, smoothing_alpha
        self.tracker = AthleteTracker(max_gap_us)
        self.quality = QualityEngine()
        self._smooth = {}

    def _reset(self):
        self.tracker.reset()
        self.quality.reset()
        self._smooth.clear()

    def run(self, reader: VideoReader, destination: Path, *, max_edge=1280,
            reset_frames: frozenset[int] = frozenset(), cancel: Cancel | None = None,
            progress: Progress | None = None):
        destination = Path(destination).resolve()
        if destination.exists():
            raise VideoError("Pose output directory already exists")
        if any(index < 0 for index in reset_frames):
            raise ValueError("Reset frame indices must be nonnegative")
        check_cancel(cancel)
        self._reset()
        model = self.estimator.initialize()
        try:
            scout_model = self.scout.initialize() if self.scout is not None else None
            try:
                return self._run(reader, destination, model, scout_model, max_edge,
                                 reset_frames, cancel, progress)
            finally:
                if self.scout is not None:
                    self.scout.release()
        finally:
            self.estimator.release()

    def _run(self, reader, destination, model, scout_model, max_edge, reset_frames, cancel, progress):
        schema = LandmarkSchema.register(self.estimator.schema())
        scout_schema = schema if self.scout is None else LandmarkSchema.register(self.scout.schema())
        base = Fraction(1, reader.metadata.time_base.denominator)
        metadata = {"contract_version": 1, "model": asdict(model),
                    "scout_model": asdict(scout_model) if scout_model else None,
                    "schema": asdict(schema), "roi_normalized": asdict(self.roi),
                    "overlay": asdict(self.overlay), "smoothing_alpha": self.smoothing_alpha,
                    "smoothing_method": "ema_observations_only" if self.smoothing_alpha else None,
                    "quality_thresholds": {"native_score": self.quality.confidence_threshold,
                                           "laplacian_variance": self.quality.blur_threshold},
                    "max_gap_us": self.tracker.max_gap_us,
                    "overlay_time_base": str(base), "source": asdict(reader.metadata),
                    "xy_units": "normalized_oriented_frame",
                    "original_xy_units": "continuous_edge_origin_source_pixels",
                    "z_units": "native_model_relative_uncalibrated_roi",
                    "confidence_semantics": "native_visibility_and_presence_not_calibrated",
                    "possible_landmark_states": ["observed", "missing", "occluded", "interpolated", "unknown"]}
        origin = None

        with TemporaryDirectory(prefix=".gymvision-pose-", dir=destination.parent) as staging:
            bundle = Path(staging) / "bundle"
            bundle.mkdir()
            with ParquetFrames(bundle / "landmarks.parquet", metadata) as output:
                def render(frame):
                    nonlocal origin
                    if origin is None:
                        origin = frame.pts * frame.time_base
                    row, pixels = self._process(frame, schema, scout_schema, reset_frames)
                    ticks = (frame.pts * frame.time_base - origin) / base
                    if ticks.denominator != 1:
                        raise VideoError("Frame timestamp is not representable in the overlay time base")
                    row["overlay_pts"] = ticks.numerator
                    row.update({"model_id": model.model_id, "model_version": model.version,
                                "schema_id": schema.schema_id})
                    output.append(row)
                    return render_overlay(pixels, row, schema.topology, self.overlay)

                mapping = VideoWriter().write_proxy(reader, bundle / "overlay.mp4", max_edge,
                                                    cancel, progress, render=render)
            clean_mapping = VideoWriter().write_proxy(reader, bundle / "clean.mp4", max_edge, cancel)
            if clean_mapping != mapping:
                raise VideoError("Clean and annotated proxy timelines differ")
            check_cancel(cancel)
            (bundle / "mapping.json").write_text(
                json.dumps({"mapping": asdict(mapping), "schema_id": schema.schema_id,
                            "model": asdict(model),
                            "video_summary": asdict(reader.summary)}, default=str, indent=2),
                encoding="utf-8")
            check_cancel(cancel)
            if destination.exists():
                raise VideoError("Pose output directory already exists")
            bundle.rename(destination)
        return mapping

    def _process(self, frame: VideoFrame, schema, scout_schema, reset_frames):
        manual_reset = frame.index in reset_frames
        if manual_reset:
            self._reset()
        pixels = np.frombuffer(frame.image, dtype=np.uint8).reshape(frame.height, frame.width, 3)
        region = self.roi.bounds(frame)
        left, top, right, bottom = region
        crop = Frame(right - left, bottom - top, pixels[top:bottom, left:right].tobytes())
        candidates = self.detect_candidates(crop)
        groups = ()
        box = None
        disagreement = False
        if len(candidates) == 1:
            scout_box = reliable_box(candidates[0], scout_schema, region, frame)
            if scout_box is not None:
                groups = candidates[0] if self.scout is None else self.estimator.infer(crop)
                box = reliable_box(groups, schema, region, frame)
                disagreement = box is not None and not consistent(scout_box, box)
        decision = self.tracker.update(frame.timestamp_us, len(candidates), box, disagreement)
        rows = landmark_rows(groups, schema, decision, region, frame)
        signals = self.quality.assess(pixels, rows, frame.timestamp_us, decision)
        self._apply_smoothing(rows, decision)
        transform = frame.transform
        return ({"video_id": frame.video_id, "source_id": frame.source_id,
                 "frame_index": frame.index, "source_pts": frame.pts,
                 "time_base_numerator": frame.time_base.numerator,
                 "time_base_denominator": frame.time_base.denominator,
                 "timestamp_us": frame.timestamp_us, "track_id": decision.track_id,
                 "track_state": decision.state, "track_event": decision.event,
                 "manual_reset": manual_reset, "candidate_count": len(candidates),
                 "bbox": asdict(box) if decision.accepted else None,
                 "width": frame.width, "height": frame.height,
                 "original_width": transform.source_width, "original_height": transform.source_height,
                 "rotation_ccw": transform.rotation_ccw, "landmarks": rows,
                 "quality": [asdict(signal) for signal in signals]}, pixels)

    def _apply_smoothing(self, rows, decision):
        alpha = self.smoothing_alpha
        if alpha is None:
            return
        previous = self._smooth if decision.event == "continued" else {}
        current = {}
        for point in rows:
            if point["state"] != "observed":
                continue
            key = point["group"], point["index"]
            x, y = point["x"], point["y"]
            px, py = previous.get(key, (x, y))
            sx, sy = alpha * x + (1 - alpha) * px, alpha * y + (1 - alpha) * py
            point["smoothed_x"], point["smoothed_y"] = sx, sy
            current[key] = sx, sy
        self._smooth = current
