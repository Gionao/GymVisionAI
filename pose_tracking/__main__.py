"""Process a local video and publish a synchronized pose bundle."""
import argparse
from dataclasses import asdict, fields
import json
import logging
import os
from pathlib import Path

from ai.mediapipe_estimator import MediaPipeEstimator
from ai.pose import BackendUnavailable
from video_processing.contracts import VideoError
from video_processing.probe import VideoProbe
from video_processing.reader import VideoReader

from .geometry import Region
from .overlay import OverlayOptions
from .pipeline import PosePipeline


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--ffprobe", default=os.environ.get("GYMVISION_FFPROBE", "ffprobe"))
    parser.add_argument("--models", type=Path,
                        default=Path(os.environ.get("GYMVISION_POSE_MODELS", ".runtime/pose-models")))
    parser.add_argument("--model", choices=("lite", "full", "holistic"), default="lite")
    parser.add_argument("--profile", choices=("body", "wholebody", "high_detail"))
    parser.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--allow-cpu-fallback", action="store_true")
    parser.add_argument("--roi", nargs=4, type=float, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--reset-frame", type=int, action="append", default=[])
    parser.add_argument("--max-gap-us", type=int, default=500_000)
    parser.add_argument("--smoothing-alpha", type=float)
    parser.add_argument("--max-edge", type=int, default=1280)
    defaults = OverlayOptions()
    for field in fields(defaults):
        parser.add_argument("--" + field.name.replace("_", "-"),
                            action=argparse.BooleanOptionalAction, default=getattr(defaults, field.name))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        options = OverlayOptions(**{field.name: getattr(args, field.name) for field in fields(defaults)})
        roi = Region(*args.roi) if args.roi is not None else Region()
        profile = args.profile or ("wholebody" if args.model == "holistic" else "body")
        scout = None
        if args.model == "holistic":
            estimator = MediaPipeEstimator("mediapipe-holistic-legacy", None, profile,
                                           args.device, args.allow_cpu_fallback)
            scout = MediaPipeEstimator("mediapipe-pose-lite", args.models / "pose_landmarker_lite.task",
                                       "body", args.device, args.allow_cpu_fallback, max_poses=2)
        else:
            estimator = MediaPipeEstimator(f"mediapipe-pose-{args.model}",
                                           args.models / f"pose_landmarker_{args.model}.task",
                                           profile, args.device, args.allow_cpu_fallback, max_poses=2)
        detector = scout if scout is not None else estimator
        pipeline = PosePipeline(estimator, detector.infer_candidates, scout=scout, roi=roi,
                                max_gap_us=args.max_gap_us, smoothing_alpha=args.smoothing_alpha,
                                overlay=options)
        reader = VideoReader(args.source, probe=VideoProbe(ffprobe=args.ffprobe))
        mapping = pipeline.run(reader, args.destination, max_edge=args.max_edge,
                               reset_frames=frozenset(args.reset_frame))
    except (VideoError, BackendUnavailable, OSError, ValueError) as error:
        logging.error("%s", error)
        return 1
    except KeyboardInterrupt:
        logging.info("Pose processing cancelled")
        return 130
    print(json.dumps(asdict(mapping), default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
