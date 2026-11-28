"""Render configurable verification overlays in oriented frame coordinates."""
from dataclasses import dataclass
import math

import cv2


@dataclass(frozen=True)
class OverlayOptions:
    skeleton: bool = True
    points: bool = True
    hands: bool = True
    feet: bool = True
    face: bool = False
    bbox: bool = True
    confidence: bool = False
    track_id: bool = True


def render_overlay(pixels, row, topology, options: OverlayOptions):
    image = pixels.copy()
    height, width = image.shape[:2]
    visible = {}
    for point in row["landmarks"]:
        group, name = point["group"], point["name"]
        face = group == "face" or (group == "pose" and
                                   any(part in name for part in ("nose", "eye", "ear", "mouth")))
        hand = group in ("left_hand", "right_hand") or (
            group == "pose" and name.split("_", 1)[-1] in {"pinky", "index", "thumb"})
        if (point["state"] != "observed" or (face and not options.face)
                or (hand and not options.hands)
                or (group == "pose" and ("heel" in name or "foot_index" in name) and not options.feet)):
            continue
        x = point["x"] if point["smoothed_x"] is None else point["smoothed_x"]
        y = point["y"] if point["smoothed_y"] is None else point["smoothed_y"]
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            continue
        center = min(width - 1, round(x * width)), min(height - 1, round(y * height))
        visible[(group, point["index"])] = center
        if options.points:
            cv2.circle(image, center, 2, (255, 230, 80), -1, cv2.LINE_AA)
        if options.confidence and point["visibility"] is not None:
            cv2.putText(image, f'{point["visibility"]:.2f}', center, cv2.FONT_HERSHEY_SIMPLEX,
                        0.35, (255, 255, 255), 1, cv2.LINE_AA)
    if options.skeleton:
        for group in topology:
            for first, second in group.connections:
                a = visible.get((group.group, first))
                b = visible.get((group.group, second))
                if a is not None and b is not None:
                    cv2.line(image, a, b, (70, 230, 210), 1, cv2.LINE_AA)
    box = row["bbox"]
    if options.bbox and box:
        x0 = min(width - 1, max(0, math.floor(box["left"] * width)))
        y0 = min(height - 1, max(0, math.floor(box["top"] * height)))
        x1 = min(width - 1, max(0, math.ceil(box["right"] * width)))
        y1 = min(height - 1, max(0, math.ceil(box["bottom"] * height)))
        cv2.rectangle(image, (x0, y0), (x1, y1), (120, 255, 100), 1)
    if options.track_id:
        short_id = row["track_id"][:8] if row["track_id"] else "-"
        labels = {"waiting": "In attesa", "tracking": "Tracciato",
                  "lost": "Perso", "suspended": "Sospeso"}
        cv2.putText(image, f'{labels[row["track_state"]]} {short_id}', (6, 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return image.tobytes()
