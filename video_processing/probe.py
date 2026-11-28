"""Probe a local ISO BMFF file and fingerprint its original bytes."""
import hashlib
import json
import logging
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
import subprocess
from time import monotonic

from .contracts import Cancel, VideoError, VideoLimitError, VideoLimits, VideoMetadata, check_cancel

LOGGER = logging.getLogger(__name__)
CODECS = {"h264", "hevc"}


@dataclass(frozen=True)
class InspectedVideo:
    path: Path
    metadata: VideoMetadata
    identity: tuple[int, int, int, int]


def file_identity(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def optional_int(value):
    return None if value in (None, "", "N/A") else int(value)


def optional_rate(value):
    return None if value in (None, "0/0", "N/A") else Fraction(value)


def read_rotation(stream):
    matrices = [data for data in stream.get("side_data_list", [])
                if data.get("side_data_type") == "Display Matrix"]
    if matrices:
        matrix = matrices[0]
        rows = [line.split(":", 1)[1].split() for line in matrix["displaymatrix"].splitlines()
                if ":" in line]
        if len(rows) != 3 or any(len(row) != 3 for row in rows):
            raise VideoError("Invalid display matrix")
        a, b, u, c, d, v, _, _, w = (int(value) for row in rows for value in row)
        rotations = {(65536, 0, 0, 65536): 0, (0, -65536, 65536, 0): 90,
                     (-65536, 0, 0, -65536): 180, (0, 65536, -65536, 0): 270}
        if (a, b, c, d) not in rotations or (u, v, w) != (0, 0, 1 << 30):
            raise VideoError("Display matrix requires an unsupported non-orthogonal or mirrored transform")
        return rotations[(a, b, c, d)]
    raw = Fraction(stream.get("tags", {}).get("rotate", "0"))
    if raw % 90:
        raise VideoError("Only right-angle orientation is supported")
    return int(raw) % 360


class VideoProbe:
    def __init__(self, limits: VideoLimits | None = None, ffprobe: str = "ffprobe",
                 timeout_seconds: float = 30):
        if timeout_seconds <= 0:
            raise ValueError("Probe timeout must be positive")
        self.limits = limits if limits is not None else VideoLimits()
        self.ffprobe = ffprobe
        self.timeout_seconds = timeout_seconds

    def _probe_json(self, path, cancel):
        entries = ("format=format_name,duration:"
                   "stream=index,codec_type,codec_name,width,height,sample_aspect_ratio,time_base,"
                   "start_pts,duration_ts,nb_frames,avg_frame_rate,r_frame_rate:"
                   "stream_disposition=default,attached_pic:stream_tags=rotate:"
                   "stream_side_data=side_data_type,displaymatrix")
        command = [self.ffprobe, "-v", "error", "-protocol_whitelist", "file",
                   "-enable_drefs", "0", "-show_entries", entries, "-of", "json",
                   "-i", str(path)]
        try:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                deadline = monotonic() + self.timeout_seconds
                try:
                    while True:
                        check_cancel(cancel)
                        remaining = deadline - monotonic()
                        if remaining <= 0:
                            raise VideoError("FFprobe timed out")
                        try:
                            output, error = process.communicate(timeout=min(remaining, 0.2))
                            break
                        except subprocess.TimeoutExpired:
                            continue
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.communicate()
                if process.returncode or error.strip():
                    detail = error.decode("utf-8", errors="replace").strip().splitlines()
                    raise VideoError(f"FFprobe rejected the input: {detail[-1] if detail else process.returncode}")
                return json.loads(output)
        except OSError as error:
            raise VideoError(f"FFprobe could not be executed: {error}") from error
        except (ValueError, UnicodeError) as error:
            raise VideoError("FFprobe returned invalid JSON") from error

    def inspect(self, path: Path, source_id: str | None = None,
                cancel: Cancel | None = None) -> InspectedVideo:
        check_cancel(cancel)
        path = Path(path).resolve()
        if path.suffix.lower() not in {".mp4", ".mov"} or not path.is_file():
            raise VideoError("Expected a local MP4 or MOV file")
        try:
            identity = file_identity(path.stat())
            size = identity[2]
            if size == 0:
                raise VideoError("The source file is empty")
            if size > self.limits.max_bytes:
                raise VideoLimitError("Source exceeds the configured size limit")
            info = self._probe_json(path, cancel)
            metadata_values = self._metadata(info, path)
            checksum = hashlib.sha256()
            with path.open("rb") as original:
                while chunk := original.read(1024 * 1024):
                    check_cancel(cancel)
                    checksum.update(chunk)
                if original.tell() != size:
                    raise VideoError("Source changed during inspection")
            if file_identity(path.stat()) != identity:
                raise VideoError("Source changed during inspection")
        except (OSError, KeyError, TypeError, ValueError, ZeroDivisionError) as error:
            raise VideoError(f"Invalid input or video metadata: {error}") from error
        digest = checksum.hexdigest()
        metadata = VideoMetadata(digest, source_id if source_id is not None else digest,
                                 digest, size, *metadata_values)
        LOGGER.info("Probed video codec=%s bytes=%d stream=%d", metadata.codec, size,
                    metadata.stream_index)
        return InspectedVideo(path, metadata, identity)

    def probe(self, path: Path, source_id: str | None = None,
              cancel: Cancel | None = None) -> VideoMetadata:
        return self.inspect(path, source_id, cancel).metadata

    def _metadata(self, info, path):
        container = info["format"]
        if not {"mov", "mp4"}.intersection(container["format_name"].split(",")):
            raise VideoError("Source container is not MP4/MOV")
        tracks = [track for track in info["streams"] if track["codec_type"] == "video"
                  and not track.get("disposition", {}).get("attached_pic")]
        if not tracks:
            raise VideoError("No video stream found")
        stream = next((track for track in tracks if track.get("disposition", {}).get("default")),
                      tracks[0])
        codec = stream.get("codec_name")
        if codec not in CODECS:
            raise VideoError(f"Unsupported video codec: {codec}")
        width, height = int(stream["width"]), int(stream["height"])
        self.limits.check_dimensions(width, height)
        if stream.get("sample_aspect_ratio") not in (None, "N/A", "0:1", "1:1"):
            raise VideoError("Non-square pixel geometry is not supported")
        rotation = read_rotation(stream)
        if rotation in (90, 270):
            self.limits.check_dimensions(height, width)
        time_base = Fraction(stream["time_base"])
        if time_base <= 0:
            raise VideoError("Invalid video time base")
        duration_ts = optional_int(stream.get("duration_ts"))
        duration = duration_ts * time_base if duration_ts is not None else None
        if duration is None and container.get("duration") not in (None, "N/A"):
            duration = Fraction(container["duration"])
        if duration is not None and duration < 0:
            raise VideoError("Invalid negative video duration")
        if duration is not None:
            self.limits.check_duration(duration)
        warnings = []
        if len(tracks) > 1:
            warnings.append("multiple_video_tracks_selected_one")
        rate = optional_rate(stream.get("avg_frame_rate"))
        nominal = optional_rate(stream.get("r_frame_rate"))
        if path.suffix.lower() == ".mov" or any(value and value >= 60 for value in (rate, nominal)):
            warnings.append("capture_or_slow_motion_edit_timeline_not_reconstructed")
        if duration is None:
            warnings.append("duration_not_declared")
        return (path.suffix.lower().lstrip("."), codec, int(stream["index"]), width, height, rotation,
                time_base, optional_int(stream.get("start_pts")),
                round(duration * 1_000_000) if duration is not None else None,
                optional_int(stream.get("nb_frames")), rate, nominal, tuple(warnings))
