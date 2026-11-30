"""Read existing pose bundles and create portable, privacy-filtered exports."""
import argparse
import csv
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import av
from PIL import Image
import pyarrow.parquet as pq

from .export import ParquetFrames
from video_processing.reader import FrameNormalizer

EXPORT_NAMES = {
    "mp4": "annotato.mp4", "json": "landmark.json", "csv": "landmark.csv",
    "parquet": "landmark.parquet", "report": "prestazioni.json", "text": "prestazioni.txt",
}
TIMING = ("frame_index", "source_pts", "time_base_numerator", "time_base_denominator", "overlay_pts")
CSV_FIELDS = (*TIMING, "timestamp_us", "group", "index", "name", "state", "provenance",
              "x", "y", "z", "original_x", "original_y", "smoothed_x", "smoothed_y", "visibility", "presence")
MODEL_FIELDS = ("model_id", "version", "profile", "runtime", "runtime_version",
                "requested_device", "effective_device")
CONFIG_FIELDS = ("model_id", "profile", "requested_device", "allow_cpu_fallback", "roi",
                 "smoothing_alpha", "reset_frames", "max_edge")
PAGE_SIZE = 32


def rows(parquet, columns=None):
    for batch in parquet.iter_batches(batch_size=PAGE_SIZE, columns=columns):
        yield from batch.to_pylist()


def selected_fields(record, fields):
    return {key: record[key] for key in fields if key in record}


def is_face(point):
    return point["group"] == "face" or (point["group"] == "pose" and any(
        part in point["name"] for part in ("nose", "eye", "ear", "mouth")))


def public_row(row, include_face):
    return {key: value for key, value in row.items() if key not in {"source_id", "landmarks"}} | {
        "landmarks": [point for point in row["landmarks"] if include_face or not is_face(point)],
    }


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def index(parquet, detail):
    mapping = detail["mapping"]
    timing, markers = [], []
    previous_tick, previous_state, previous_signals = -1, None, set()
    truncated = False
    fields = [*TIMING, "track_state", "quality"]
    for row in rows(parquet, fields):
        tick, frame_index = row["overlay_pts"], row["frame_index"]
        if tick <= previous_tick or frame_index != len(timing):
            raise ValueError("Non-increasing replay index")
        timing.append([str(tick), str(row["source_pts"])])
        state = row["track_state"]
        signals = {signal["code"] for signal in row["quality"] if signal["code"] != "laplacian_variance"}
        entries = [("quality", code) for code in sorted(signals - previous_signals)]
        if state != previous_state and (previous_state is not None or state in {"lost", "suspended"}):
            entries.append(("tracking", state))
        for kind, code in entries:
            if len(markers) < 1000:
                markers.append({"index": frame_index, "kind": kind, "code": code})
            else:
                truncated = True
        previous_tick, previous_state, previous_signals = tick, state, signals
    if not timing or len(timing) != mapping["frame_count"] or timing[0][0] != "0":
        raise ValueError("Frame count or origin differs from mapping")
    metadata = json.loads(parquet.schema_arrow.metadata[b"gymvision.pose"])
    return {"mapping": mapping, "timing": timing, "markers": markers, "markers_truncated": truncated,
            "topology": metadata["schema"]["topology"],
            "model": selected_fields(detail["model"], MODEL_FIELDS)}


def page(parquet, start):
    groups = parquet.metadata
    offset = 0
    result = []
    for group in range(groups.num_row_groups):
        count = groups.row_group(group).num_rows
        if offset + count > start:
            batch = parquet.read_row_group(group).to_pylist()
            result.extend(batch[max(0, start - offset):max(0, start - offset) + PAGE_SIZE - len(result)])
        offset += count
        if len(result) == PAGE_SIZE:
            break
    return result


def snapshot(path, target, output, stream_index=0, rotation=0):
    with av.open(str(path), mode="r", format="mov", options={"enable_drefs": "0"}) as media:
        stream = media.streams[stream_index]
        stream.codec_context.options = {"max_pixels": str(4096 * 2160)}
        seek = target / Fraction(stream.time_base)
        media.seek(seek.numerator // seek.denominator, stream=stream, backward=True)
        for frame in media.decode(stream):
            if frame.pts is None:
                continue
            timestamp = frame.pts * Fraction(frame.time_base)
            if timestamp == target:
                dimensions = (frame.height, frame.width) if rotation in (90, 270) else (frame.width, frame.height)
                Image.frombytes("RGB", dimensions, FrameNormalizer().normalize(frame, rotation)).save(output)
                return
            if timestamp > target:
                break
    raise ValueError("Indexed presentation timestamp could not be decoded")


def manifest(detail, provenance, faces):
    mapping = detail["mapping"]
    return {
        "version": 1, "source_sha256": mapping["video_id"], "schema_id": detail["schema_id"],
        "model": selected_fields(detail["model"], MODEL_FIELDS),
        "configuration": selected_fields(provenance["configuration"], CONFIG_FIELDS),
        "code_version": provenance["code_version"], "face_landmarks_included": faces,
        "annotated_video_contains_face_landmarks": False,
        "coordinate_system": {
            "xy": "normalized_oriented_frame", "original_xy": "continuous_edge_origin_source_pixels",
            "z": "native_model_relative_uncalibrated_roi", "confidence": "native_visibility_and_presence",
        },
        "mapping": mapping,
    }


def report(detail, provenance):
    count = detail["mapping"]["frame_count"]
    elapsed = provenance["duration_ms"]
    processing_fps = count * 1000 / elapsed if elapsed and elapsed > 0 else None
    return {"frames": count, "worker_duration_ms": elapsed, "worker_frames_per_second": processing_fps,
            "cadence": detail["video_summary"]["cadence"], "inference_latency_ms": None,
            "gpu_usage": None}


def make_export(parquet, detail, provenance, overlay, output, kinds, include_face):
    metadata = manifest(detail, provenance, include_face)
    perf = report(detail, provenance)
    with TemporaryDirectory(dir=output.parent) as folder:
        folder = Path(folder)
        files = {}
        for kind in kinds:
            path = folder / EXPORT_NAMES[kind]
            if kind == "mp4":
                path = overlay
            elif kind == "json":
                with path.open("w", encoding="utf8") as handle:
                    handle.write('{"manifest":' + json.dumps(metadata) + ',"frames":[')
                    for index, row in enumerate(rows(parquet)):
                        if index:
                            handle.write(",")
                        json.dump(public_row(row, include_face), handle, allow_nan=False)
                    handle.write("]}")
            elif kind == "csv":
                with path.open("w", encoding="utf8", newline="") as handle:
                    writer = csv.DictWriter(handle, CSV_FIELDS, extrasaction="ignore")
                    writer.writeheader()
                    for row in rows(parquet):
                        for point in public_row(row, include_face)["landmarks"]:
                            writer.writerow(row | point)
            elif kind == "parquet":
                with ParquetFrames(path, metadata) as writer:
                    for row in rows(parquet):
                        writer.append(public_row(row, include_face))
            elif kind == "report":
                path.write_text(json.dumps({"manifest": metadata, "performance": perf}, indent=2), encoding="utf8")
            elif kind == "text":
                rate = perf["worker_frames_per_second"]
                rate_text = f"{rate:.2f}" if rate is not None else "non misurato"
                path.write_text(
                    f"GymVision · Prestazioni\nFrame: {perf['frames']}\n"
                    f"Durata worker (ms): {perf['worker_duration_ms'] if perf['worker_duration_ms'] is not None else 'non misurata'}\n"
                    f"Frame/s end-to-end del worker: {rate_text}\n"
                    "Latenza di inferenza e utilizzo GPU: non misurati\n\n"
                    + json.dumps(metadata, indent=2), encoding="utf8")
            files[kind] = path
        if output.suffix == ".zip":
            with ZipFile(output, "w") as bundle:
                bundle.writestr("manifest.json", json.dumps(metadata | {"files": [
                    {"name": EXPORT_NAMES[kind], "sha256": digest(path), "size_bytes": path.stat().st_size}
                    for kind, path in files.items()
                ]}, indent=2))
                for kind, path in files.items():
                    bundle.write(path, EXPORT_NAMES[kind], compress_type=ZIP_STORED if kind in {"mp4", "parquet"} else ZIP_DEFLATED)
        else:
            path = next(iter(files.values()))
            if path == overlay:
                copyfile(path, output)
            else:
                path.replace(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("index", "page", "frame", "export"))
    parser.add_argument("parquet", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--media", type=Path)
    parser.add_argument("--stream-index", type=int, default=0)
    parser.add_argument("--original", action="store_true")
    parser.add_argument("--faces", action="store_true")
    parser.add_argument("--kinds", nargs="+", choices=tuple(EXPORT_NAMES))
    parser.add_argument("--provenance", type=Path)
    args = parser.parse_args()
    parquet = pq.ParquetFile(args.parquet)
    detail = json.loads(args.mapping.read_text(encoding="utf8"))
    if args.operation == "index":
        result = index(parquet, detail)
    elif args.operation == "page":
        result = [public_row(row, args.faces) for row in page(parquet, args.index)]
    elif args.operation == "frame":
        row = next(iter(page(parquet, args.index)))
        if args.original:
            target = Fraction(row["source_pts"] * row["time_base_numerator"], row["time_base_denominator"])
            snapshot(args.media, target, args.output, args.stream_index, row["rotation_ccw"])
        else:
            snapshot(args.media, row["overlay_pts"] * Fraction(detail["mapping"]["proxy_time_base"]), args.output)
        return
    else:
        provenance = json.loads(args.provenance.read_text(encoding="utf8"))
        make_export(parquet, detail, provenance, args.media, args.output, args.kinds, args.faces)
        return
    args.output.write_text(json.dumps(result, allow_nan=False, separators=(",", ":")), encoding="utf8")


if __name__ == "__main__":
    main()
