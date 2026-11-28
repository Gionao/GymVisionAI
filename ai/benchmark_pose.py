"""Measure single-frame inference on generated, non-personal RGB fixtures."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from .mediapipe_estimator import MediaPipeEstimator, registry
from .pose import Frame


def synthetic_frames():
    import cv2
    import numpy as np

    image = np.full((480, 640, 3), 230, dtype=np.uint8)
    blank = Frame(640, 480, image.tobytes())
    skin, shirt, pants = (200, 151, 116), (45, 100, 180), (35, 47, 66)
    for start, end in [((269, 161), (218, 245)), ((218, 245), (183, 201)),
                       ((371, 161), (423, 245)), ((423, 245), (454, 198))]:
        cv2.line(image, start, end, skin, 26, cv2.LINE_AA)
        cv2.circle(image, end, 13, skin, -1, cv2.LINE_AA)
    for start, end in [((291, 275), (269, 374)), ((269, 374), (249, 442)),
                       ((349, 275), (363, 374)), ((363, 374), (390, 442))]:
        cv2.line(image, start, end, pants, 34, cv2.LINE_AA)
    cv2.ellipse(image, (250, 444), (26, 11), 0, 0, 360, pants, -1)
    cv2.ellipse(image, (393, 444), (26, 11), 0, 0, 360, pants, -1)
    cv2.rectangle(image, (306, 111), (334, 152), skin, -1)
    cv2.fillConvexPoly(image, np.array([[269, 148], [371, 148], [352, 283], [288, 283]]), shirt)
    cv2.ellipse(image, (320, 90), (33, 44), 0, 0, 360, skin, -1, cv2.LINE_AA)
    for x in (308, 332):
        cv2.circle(image, (x, 85), 3, pants, -1, cv2.LINE_AA)
    cv2.line(image, (310, 108), (330, 108), pants, 2, cv2.LINE_AA)
    return {"blank": blank, "illustration": Frame(640, 480, image.tobytes())}


def main():
    import psutil

    parser = argparse.ArgumentParser()
    parser.add_argument("model_id", choices=[entry["id"] for entry in registry()
                                              if entry["status"] == "integrated"])
    parser.add_argument("model_path", type=Path, nargs="?")
    parser.add_argument("--profile", choices=("body", "wholebody", "high_detail"), default="body")
    parser.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--allow-cpu-fallback", action="store_true")
    parser.add_argument("--iterations", type=int, default=30)
    args = parser.parse_args()
    if args.iterations < 2:
        parser.error("--iterations must be at least 2")
    frames = synthetic_frames()
    estimator = MediaPipeEstimator(args.model_id, args.model_path, args.profile,
                                   args.device, args.allow_cpu_fallback)
    process = psutil.Process()
    baseline = process.memory_info().rss
    metadata = estimator.initialize()
    try:
        results = {}
        for name, frame in frames.items():
            for _ in range(3):
                estimator.infer(frame)
            elapsed = []
            rss = []
            counts = {}
            for _ in range(args.iterations):
                start = perf_counter()
                result = estimator.infer(frame)
                elapsed.append((perf_counter() - start) * 1000)
                rss.append(process.memory_info().rss)
                for group in result:
                    counts.setdefault(group.name, len(group.points))
            if name == "blank" and counts:
                raise RuntimeError("Unexpected detection on blank fixture")
            results[name] = {"p50_ms": round(median(elapsed), 3),
                             "p95_ms": round(quantiles(elapsed, n=100, method="inclusive")[94], 3),
                             "max_sampled_rss_bytes": max(rss), "observed_landmarks": counts}
    finally:
        estimator.release()
    print(json.dumps({"model": asdict(metadata), "iterations_per_fixture": args.iterations,
                      "baseline_rss_bytes": baseline, "fixtures": results}, indent=2))


if __name__ == "__main__":
    main()
