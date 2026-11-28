"""Typed, bounded Parquet output for frame-aligned pose results."""
import json

import pyarrow as pa
import pyarrow.parquet as pq

FLOAT = pa.float64()
STRING = pa.string()
BOX = pa.struct([(name, FLOAT) for name in ("left", "top", "right", "bottom")])
LANDMARK = pa.struct([
    ("group", STRING), ("index", pa.int32()), ("name", STRING),
    ("state", STRING), ("provenance", STRING),
    *((name, FLOAT) for name in ("x", "y", "z", "original_x", "original_y",
                                "visibility", "presence", "smoothed_x", "smoothed_y")),
])
SIGNAL = pa.struct([("code", STRING), ("provenance", STRING), ("value", FLOAT)])
SCHEMA = pa.schema([
    ("video_id", STRING), ("source_id", STRING),
    *((name, pa.int64()) for name in ("frame_index", "source_pts", "time_base_numerator",
                                     "time_base_denominator", "timestamp_us", "overlay_pts")),
    *((name, pa.int32()) for name in ("candidate_count", "width", "height", "original_width",
                                     "original_height", "rotation_ccw")),
    *((name, STRING) for name in ("track_id", "track_state", "track_event",
                                  "model_id", "model_version", "schema_id")),
    ("manual_reset", pa.bool_()), ("bbox", BOX),
    ("landmarks", pa.list_(LANDMARK)), ("quality", pa.list_(SIGNAL)),
])


class ParquetFrames:
    def __init__(self, path, metadata):
        arrow_schema = SCHEMA.with_metadata({
            b"gymvision.pose": json.dumps(metadata, default=str, sort_keys=True).encode("utf-8")
        })
        self.writer = pq.ParquetWriter(path, arrow_schema, compression="zstd")
        self.rows = []

    def __enter__(self):
        return self

    def append(self, row):
        self.rows.append(row)
        if len(self.rows) == 64:
            self.flush()

    def flush(self):
        if self.rows:
            self.writer.write_table(pa.Table.from_pylist(self.rows, schema=self.writer.schema))
            self.rows.clear()

    def __exit__(self, exception_type, *_):
        try:
            if exception_type is None:
                self.flush()
        finally:
            self.writer.close()
