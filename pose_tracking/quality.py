"""Observed diagnostics and separately labelled heuristics."""
from dataclasses import dataclass
from math import hypot
from typing import Literal

import cv2
import numpy as np


@dataclass(frozen=True)
class Signal:
    code: str
    provenance: Literal["observed", "heuristic"]
    value: float | None = None


class QualityEngine:
    def __init__(self, confidence_threshold=0.5, blur_threshold=40.0):
        self.confidence_threshold = confidence_threshold
        self.blur_threshold = blur_threshold
        self.reset()

    def reset(self):
        self._previous = {}
        self._velocity = {}
        self._timestamp = None

    def assess(self, pixels, rows, timestamp_us, decision):
        signals = []
        if not decision.accepted:
            if decision.event == "no_reliable_skeleton":
                signals.append(Signal("skeleton_unavailable", "observed"))
            if decision.state == "suspended":
                measured = decision.event == "multiple_candidates"
                signals.append(Signal("tracking_" + decision.event, "observed" if measured else "heuristic"))
            self.reset()

        gray = cv2.cvtColor(pixels, cv2.COLOR_RGB2GRAY)
        height, width = gray.shape
        scale = min(1, 320 / max(width, height))
        if scale < 1:
            gray = cv2.resize(gray, (max(1, round(width * scale)), max(1, round(height * scale))),
                              interpolation=cv2.INTER_AREA)
        blur_score = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        signals.append(Signal("laplacian_variance", "observed", blur_score))
        if blur_score < self.blur_threshold:
            signals.append(Signal("possible_blur", "heuristic", blur_score))

        observed = [point for point in rows if point["state"] == "observed"]
        if not observed:
            return signals
        low = [point for point in observed if any(
            point[field] is not None and point[field] < self.confidence_threshold
            for field in ("visibility", "presence"))]
        if low:
            signals.extend((Signal("low_native_score", "observed", float(len(low))),
                            Signal("possible_occlusion", "heuristic", float(len(low)))))
        outside = sum(not (0 <= point["x"] <= 1 and 0 <= point["y"] <= 1) for point in observed)
        if outside:
            signals.extend((Signal("landmarks_outside_frame", "observed", float(outside)),
                            Signal("possible_clipping", "heuristic", float(outside))))
        anchors = {point["name"]: (point["x"], point["y"]) for point in observed
                   if point["group"] == "pose" and point["name"] in
                   {"left_shoulder", "right_shoulder", "left_hip", "right_hip", "left_knee", "right_knee"}
                   and point not in low}
        signals.extend(self._temporal(anchors, timestamp_us))
        return signals

    def _temporal(self, anchors, timestamp_us):
        signals = []
        shared = anchors.keys() & self._previous.keys()
        dt = (timestamp_us - self._timestamp) / 1_000_000 if self._timestamp is not None else 0
        velocity = {}
        if 0 < dt <= 0.5 and shared:
            for name in shared:
                point, previous = anchors[name], self._previous[name]
                velocity[name] = ((point[0] - previous[0]) / dt, (point[1] - previous[1]) / dt)
            residuals = [hypot(v[0] - self._velocity[name][0], v[1] - self._velocity[name][1]) * dt
                         for name, v in velocity.items() if name in self._velocity]
            if len(residuals) >= 2 and sum(residuals) / len(residuals) > 0.04:
                signals.append(Signal("possible_jitter", "heuristic", sum(residuals) / len(residuals)))
            for joint in ("shoulder", "hip", "knee"):
                left, right = f"left_{joint}", f"right_{joint}"
                if left in shared and right in shared:
                    direct = (distance(anchors[left], self._previous[left])
                              + distance(anchors[right], self._previous[right]))
                    swapped = (distance(anchors[left], self._previous[right])
                               + distance(anchors[right], self._previous[left]))
                    if swapped + 0.035 < direct * 0.55:
                        signals.append(Signal("possible_left_right_swap", "heuristic", direct - swapped))
                        break
        self._previous, self._velocity, self._timestamp = anchors, velocity, timestamp_us
        return signals


def distance(point, other):
    return hypot(point[0] - other[0], point[1] - other[1])
