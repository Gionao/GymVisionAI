"""Reproducible CPU pose benchmark with an independently timed video path."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import platform
from statistics import mean, median, quantiles
from tempfile import TemporaryDirectory
from time import perf_counter

import cv2
import numpy as np
import psutil

from .benchmark_pose import synthetic_frames
from .mediapipe_estimator import MediaPipeEstimator, registry
from .pose import Frame

CORE = (11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28)
COMPONENTS = {"left_hand", "right_hand", "face"}


def corpus():
    frames = synthetic_frames()
    source = frames["illustration"]
    pixels = np.frombuffer(source.rgb, np.uint8).reshape(source.height, source.width, 3)
    covered = pixels.copy()
    covered[245:390, 180:460] = 230
    return frames | {
        "inverted": Frame(source.width, source.height, np.rot90(pixels, 2).tobytes()),
        "occluded": Frame(source.width, source.height, covered.tobytes()),
    }


def diagnostics(groups, width, height, reference=None, threshold=None):
    pose = next((group.points for group in groups if group.name == "pose"), ())
    def finite(point):
        return math.isfinite(point.x) and math.isfinite(point.y)

    core = {index: pose[index] for index in CORE if index < len(pose) and finite(pose[index])}
    result = {"core_available": len(core), "core_missing": len(CORE) - len(core),
              "additional_coverage": {group.name: sum(finite(point) for point in group.points)
                                      for group in groups if group.name in COMPONENTS},
              "feet_available": sum(index < len(pose) and finite(pose[index]) for index in (29, 30, 31, 32))}
    if reference is None:
        return result | {"accuracy": None}
    # The reference contains orientation-correct source pixels and an explicit body scale in pixels.
    points, scale = reference["points"], reference["scale_px"]
    if not math.isfinite(scale) or scale <= 0 or threshold is None or not 0 < threshold <= 1:
        raise ValueError("Ground truth requires a positive scale and a PCK threshold in (0, 1]")
    eligible = {int(i): xy for i, xy in points.items() if int(i) in CORE and xy is not None}
    if not eligible:
        raise ValueError("Reference contains no visible common landmarks")
    for xy in eligible.values():
        if (not isinstance(xy, (list, tuple)) or len(xy) != 2
                or any(isinstance(value, bool) or not isinstance(value, (int, float))
                       or not math.isfinite(value) for value in xy)
                or not (0 <= xy[0] < width and 0 <= xy[1] < height)):
            raise ValueError("Visible ground truth points must be finite pixel pairs inside the oriented frame")
    errors = [math.hypot(core[index].x * width - x, core[index].y * height - y)
              for index, (x, y) in eligible.items() if index in core]
    return result | {"accuracy": {
        "pck_threshold": threshold, "pck": sum(value / scale <= threshold for value in errors) / len(eligible),
        "mean_error_px": mean(errors) if errors else None,
        "mean_error_normalized": mean(errors) / scale if errors else None,
        "annotated_points": len(eligible), "matched_points": len(errors), "oks": None,
    }}


def write_clip(path, frames, repeats):
    import av

    with av.open(str(path), "w", format="mp4") as media:
        stream = media.add_stream("libx264", rate=24)
        first = next(iter(frames.values()))
        stream.width, stream.height = first.width, first.height
        stream.pix_fmt = "yuv420p"
        for _ in range(repeats):
            for image in frames.values():
                pixels = np.frombuffer(image.rgb, np.uint8).reshape(image.height, image.width, 3)
                frame = av.VideoFrame.from_ndarray(pixels, format="rgb24")
                for packet in stream.encode(frame):
                    media.mux(packet)
        for packet in stream.encode():
            media.mux(packet)


def timed_video(estimator, frames, iterations):
    import av

    with TemporaryDirectory() as temporary:
        clip = Path(temporary) / "fixture.mp4"
        write_clip(clip, frames, iterations)
        expected = len(frames) * iterations
        count, inference_seconds = 0, 0.0
        start = perf_counter()
        with av.open(str(clip), "r", format="mov", options={"enable_drefs": "0"}) as media:
            for decoded in media.decode(video=0):
                image = Frame(decoded.width, decoded.height, decoded.to_ndarray(format="rgb24").tobytes())
                infer_start = perf_counter()
                estimator.infer(image)
                inference_seconds += perf_counter() - infer_start
                count += 1
        elapsed = perf_counter() - start
    return {"frames": count, "expected_frames": expected, "missing_decoded_frames": max(0, expected - count),
            "seconds": elapsed, "fps": count / elapsed, "inference_seconds": inference_seconds,
            "scope": "open_decode_rgb_infer", "camera_drop": None}


def run(args):
    import av

    frames = corpus()
    corpus_info = {key: {"width": value.width, "height": value.height, "sha256_rgb": sha256(value.rgb).hexdigest()}
                   for key, value in frames.items()}
    selected = next(entry for entry in registry() if entry["id"] == args.model)
    reference = json.loads(args.reference.read_text(encoding="utf8")) if args.reference else {}
    if args.reference and reference.get("corpus") != corpus_info:
        raise ValueError("Ground truth does not match the measured corpus")
    estimator = MediaPipeEstimator(args.model, args.model_file, args.profile, "cpu", False)
    process = psutil.Process()
    start = perf_counter()
    cpu_start = process.cpu_times()
    peak_rss = process.memory_info().rss
    metadata = estimator.initialize()
    fixtures = {}
    try:
        for name, frame in frames.items():
            for _ in range(args.warmup):
                estimator.infer(frame)
            durations = []
            for _ in range(args.iterations):
                before = perf_counter()
                prediction = estimator.infer(frame)
                durations.append((perf_counter() - before) * 1000)
                peak_rss = max(peak_rss, process.memory_info().rss)
            fixtures[name] = {
                "mean_ms": mean(durations), "p50_ms": median(durations),
                "p95_ms": quantiles(durations, n=100, method="inclusive")[94],
                "inference_fps": 1000 / mean(durations),
                "diagnostics": diagnostics(prediction, frame.width, frame.height,
                                           reference.get("fixtures", {}).get(name), args.pck_threshold),
            }
        video = timed_video(estimator, frames, args.iterations)
    finally:
        estimator.release()
    cpu_end = process.cpu_times()
    duration = perf_counter() - start
    return {"schema_version": 1, "experiment": args.experiment,
            "model": asdict(metadata), "model_sha256": selected["sha256"],
            "corpus": corpus_info, "corpus_kind": "synthetic",
            "warmup_per_fixture": args.warmup, "iterations_per_fixture": args.iterations,
            "fixtures": fixtures, "video": video,
            "resources": {"platform": platform.system(), "python": platform.python_version(),
                          "processor": platform.processor(), "logical_cpus": psutil.cpu_count(),
                          "opencv": cv2.__version__, "pyav": av.__version__,
                          "provider": "MediaPipe CPU",
                          "duration_seconds": duration, "max_sampled_rss_bytes": peak_rss,
                          "process_cpu_percent_one_core": 100 * (cpu_end.user + cpu_end.system -
                                                                 cpu_start.user - cpu_start.system) / duration,
                          "vram_bytes": None, "gpu_utilization": None, "energy_joules": None},
            "temporal_quality": {"jitter": None, "tracking_losses": None, "tracking_resets": None,
                                 "left_right_swaps": None, "oks": None}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=[entry["id"] for entry in registry() if entry["status"] == "integrated"])
    parser.add_argument("--model-file", type=Path)
    parser.add_argument("--profile", default="body", choices=("body", "wholebody", "high_detail"))
    parser.add_argument("--experiment", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--iterations", type=int, default=15)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--pck-threshold", type=float)
    args = parser.parse_args()
    if not 2 <= args.iterations <= 250 or not 1 <= args.warmup <= 50:
        parser.error("Use 2–250 timed iterations and 1–50 warm-up iterations")
    if args.reference and args.pck_threshold is None:
        parser.error("Annotated evaluation requires --pck-threshold")
    result = run(args)
    with args.output.open("x", encoding="utf8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")


if __name__ == "__main__":
    main()
